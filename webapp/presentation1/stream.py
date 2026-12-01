"""Bounded live bridge with server-enforced silence and manual slide authority."""
import base64
from difflib import SequenceMatcher
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from flask import request, session
from . import live
from .deck import Tracker, tokens, validate_deck
from .learning import profile_cues, transcript_plan

WAKE = re.compile(r"\bhey[\s,!.-]+co[\s-]*pilot\b", re.I)


class PresentationState:
    def __init__(self, deck, index=0, manual=False, rehearsal=False, learned=None, plan=None):
        self.tracker = Tracker(deck, index, learned)
        self.plan = plan or []
        self.plan_cursor = 0
        self.rehearsal = rehearsal
        self.manual = manual
        self.revision = 0
        self.caption = ""
        self.offset = 0
        self.wake_end = 0
        self.answer_until = 0
        self.last_audio = 0
        self.muted = False

    def silence(self):
        self.answer_until = self.last_audio = 0

    def control(self, data):
        revision=data.get("revision")
        if isinstance(revision,int) and not isinstance(revision,bool):self.revision=revision
        if data.get("type")=="mode":
            was_manual = self.manual
            self.manual = bool(data.get("manual"))
            index = data.get("index", self.tracker.index)
            if isinstance(index, int) and not isinstance(index, bool):
                if index != self.tracker.index or was_manual and not self.manual:
                    positions = [i + 1 for i, row in enumerate(self.plan) if type(row) is int and row == index]
                    if positions:
                        self.plan_cursor = positions[0]
                    elif index == 0:
                        self.plan_cursor = 0
                self.tracker.reset(index)
            self.caption = ""
            self.offset = self.wake_end = 0
            self.silence()
        elif data.get("type")=="quiet":
            self.silence()
        elif data.get("type")=="mic":
            self.muted = not bool(data.get("enabled"))
            self.caption = ""
            self.offset = self.wake_end = 0
            self.silence()

    def feed(self, delta, now):
        if self.muted or self.rehearsal:
            return []
        self.caption += delta
        if len(self.caption)>4000:
            cut=len(self.caption)-4000
            self.caption=self.caption[cut:];self.offset+=cut
        events=[]
        matches=list(WAKE.finditer(self.caption))
        if matches and matches[-1].end()+self.offset>self.wake_end:
            self.wake_end=matches[-1].end()+self.offset
            self.answer_until=now+45;self.last_audio=0
            events.append({"t":"answer", "enabled":True, "revision":self.revision})
        if not self.manual and not self.answer_until:
            slide = self.follow_plan() if self.plan else self.tracker.feed(self.caption)
            if slide:
                self.caption="";self.offset=self.wake_end=0
                events.append({"t":"slide", **slide, "revision":self.revision})
        return events

    def follow_plan(self):
        if self.plan_cursor >= len(self.plan):
            return None
        cue = self.plan[self.plan_cursor]
        if isinstance(cue, int):
            return None
        heard = tokens(self.caption)[-90:]
        size = len(cue)
        matched = any(
            SequenceMatcher(None, cue, heard[i:i + size], autojunk=False).ratio() >= .8
            for i in range(max(0, len(heard) - size + 1))
        )
        if not matched:
            return None
        self.plan_cursor += 1
        self.caption = ""
        self.offset = self.wake_end = 0
        if self.plan_cursor < len(self.plan) and isinstance(self.plan[self.plan_cursor], int):
            target = self.plan[self.plan_cursor]
            self.plan_cursor += 1
            self.tracker.reset(target)
            return {"index": target, "reason": "Active transcript cue matched"}
        return None

    def tick(self, now):
        if self.answer_until and (now>=self.answer_until or self.last_audio and now-self.last_audio>2.2):
            self.silence()
            self.caption="";self.offset=self.wake_end=0
            return {"t":"answer", "enabled":False, "revision":self.revision}

    def audio_allowed(self, now):
        return not self.rehearsal and not self.muted and self.answer_until>now


def authorized(origin, host, token, expected):
    parsed=urlsplit(origin or "")
    return bool(parsed.scheme in ("http","https") and parsed.netloc.lower()==host.lower() and expected and isinstance(token,str) and secrets.compare_digest(token.encode(),expected.encode()))


def bridge(ws):
    send_lock=threading.Lock()
    def send(data):
        with send_lock:
            ws.send(json.dumps(data))
    azure=None
    stop=threading.Event()
    thread=None
    lock=threading.Lock()
    azure_lock=threading.Lock()
    def upstream(data):
        with azure_lock:
            azure.send(json.dumps(data))
    try:
        raw=ws.receive(timeout=8)
        if not isinstance(raw,str) or len(raw)>120000:
            send({"t":"error","error":"Start again from Presentation1."});return
        hello=json.loads(raw)
        if not isinstance(hello,dict) or not authorized(request.headers.get("Origin"),request.host,hello.get("csrf"),session.get("presentation1_csrf")):
            send({"t":"error","error":"Session expired. Refresh Presentation1."});return
        deck=validate_deck(hello.get("deck"))
        if not live.configured():
            send({"t":"error","error":"GPT-Live is unavailable. Use Manual to present."});return
        index=hello.get("index",0)
        learned=profile_cues(hello.get("profile"),deck)
        state=PresentationState(deck,index if isinstance(index,int) else 0,bool(hello.get("manual")),bool(hello.get("rehearsal")), learned,
                                transcript_plan(hello.get("transcriptPlan"), deck) if not hello.get("rehearsal") else [])
        if state.tracker.index and state.plan:
            state.plan_cursor = next((i + 1 for i, row in enumerate(state.plan) if type(row) is int and row == state.tracker.index), 0)
        azure=live.open_session(deck)
        def slide_context():
            with lock:current=state.tracker.index;manual=state.manual
            upstream({"type":"session.thinking.append","delegation_id":None,
                      "content":f"Presentation state: showing slide {current+1} of {len(deck)}, titled {deck[current]['title']}. Slide control is {'Manual' if manual else 'Auto'}. This is context only, not a request to speak. Remain silent until Hey Copilot."})
        slide_context()
        send({"t":"ready","model":"gpt-live-1","rate":24000,"learnedCues":len(learned),"rehearsal":state.rehearsal})
        started=time.monotonic()
        last_packet=[started]
        def read_browser():
            try:
                while not stop.is_set():
                    data=ws.receive(timeout=1)
                    if data is None:
                        if not getattr(ws,"connected",True):break
                        continue
                    last_packet[0]=time.monotonic()
                    if isinstance(data,(bytes,bytearray)):
                        if len(data)>48000 or len(data)%2:continue
                        with lock:muted=state.muted
                        if not muted:upstream({"type":"session.input_audio.append","audio":base64.b64encode(data).decode()})
                    elif len(data)<=4096:
                        try:control=json.loads(data)
                        except ValueError:continue
                        if not isinstance(control,dict):continue
                        kind=control.get("type")
                        if kind=="stop":break
                        if kind in ("mode","quiet","mic"):
                            with lock:
                                state.control(control)
                                # New-revision wake events must follow this acknowledgment.
                                send({"t":"answer","enabled":False,"revision":state.revision})
                            if kind=="mic":
                                upstream({"type":"session.input_audio.unmute" if control.get("enabled") else "session.input_audio.mute"})
                            elif kind=="mode":slide_context()
            except Exception:
                pass
            finally:stop.set()
        thread=threading.Thread(target=read_browser,daemon=True);thread.start()
        while not stop.is_set():
            now=time.monotonic()
            if now-started>3600 or now-last_packet[0]>35:
                send({"t":"error","error":"Presentation session ended. Press Start to reconnect."});break
            with lock:expired=state.tick(now)
            if expired:send(expired)
            try:event=json.loads(azure.recv(timeout=.2))
            except TimeoutError:continue
            kind=event.get("type")
            if kind=="session.input_transcript.delta":
                delta=event.get("delta","")
                if not isinstance(delta,str):continue
                # Never store microphone data or presentation transcripts on the server.
                with lock:events=state.feed(delta,now)
                send({"t":"caption","delta":delta,"startMs":event.get("start_ms"),"endMs":event.get("end_ms")})
                for data in events:send(data)
                if any(data["t"]=="slide" for data in events):slide_context()
            elif kind=="session.output_audio.delta":
                with lock:allowed=state.audio_allowed(now);revision=state.revision
                if allowed:
                    encoded=event.get("delta","")
                    try:audio=base64.b64decode(encoded,validate=True)
                    except (ValueError,TypeError):continue
                    if len(audio)>192000 or len(audio)%2:continue
                    audible=any(abs(int.from_bytes(audio[i:i+2],"little",signed=True))>180 for i in range(0,len(audio),2))
                    if audible:
                        with lock:state.last_audio=now
                    send({"t":"audio","b64":encoded,"revision":revision})
            elif kind=="session.output_transcript.delta":
                with lock:allowed=state.audio_allowed(now);revision=state.revision
                if allowed:send({"t":"answer_caption","delta":str(event.get("delta", "")),"revision":revision})
            elif kind=="session.delegation.created":
                delegation=event.get("delegation") or {}
                with lock:allowed=state.audio_allowed(now)
                if allowed and delegation.get("id"):
                    upstream({"type":"session.thinking.append","delegation_id":delegation["id"],"content":"No external tools are available. Answer briefly using the prepared presentation or your existing knowledge. Acknowledge missing information; do not invent tool results."})
            elif kind=="error":
                send({"t":"error","error":"GPT-Live interrupted. Press Stop, then Start; Manual still works."});break
            elif kind=="session.closed":break
    except (ValueError,TypeError) as error:
        try:send({"t":"error","error":str(error)[:180]})
        except Exception:pass
    except Exception:
        try:send({"t":"error","error":"Could not connect to GPT-Live. Try Start again or use Manual."})
        except Exception:pass
    finally:
        stop.set()
        if azure:
            try:upstream({"type":"session.close"})
            except Exception:pass
            try:azure.close()
            except Exception:pass
        if thread:thread.join(timeout=1.2)
        try:ws.close()
        except Exception:pass


def register_stream(sock):
    @sock.route("/presentation1/stream",endpoint="presentation1_stream")
    def presentation_stream(ws):
        bridge(ws)
