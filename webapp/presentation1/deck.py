"""Safe, editable HTML-slide content and the script-following contract."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

LEGACY_DEMO = [
    {"title": "Your story starts here.", "body": "Presentation1\nA stage for your ideas.\n\nYour full presentation is coming soon.", "script": "Welcome to Presentation1. This is the foundation for my upcoming presentation. Today I will show how my voice can guide the slides.", "cue": "Welcome to Presentation1"},
    {"title": "Let your voice lead.", "body": "Speak naturally.\nLet the slides follow.\n\nAuto follows the opening cue or prepared script for the next slide.", "script": "Let your voice lead the presentation. The app listens to my speech and follows the prepared script. I can move at my own pace.", "cue": "Let your voice lead"},
    {"title": "A quiet copilot.", "body": "Listening, without interrupting.\n\nSay “Hey Copilot” and ask a question.\nOne brief answer, then back to silent listening.", "script": "A quiet copilot stays in the background. It does not interrupt my presentation. When I need help I can use the activation phrase and ask a question.", "cue": "A quiet copilot"},
    {"title": "You stay in control.", "body": "Auto when you want it.\nManual whenever you need it.\n\nUse the arrows or your keyboard. Add your script in Edit deck.", "script": "You stay in control throughout the presentation. I can switch to manual mode at any time. The arrow keys and buttons control the slides until I choose auto again.", "cue": "You stay in control"},
]

from .content import TALK_DECK
DEFAULT_DECK = TALK_DECK
TRANSITIONS = {"scatter","cascade","glide","fade","none"}
VISUALS = {"credit","agenda","activation","pipeline","foundry","tokens","harness-intro","harness","terminal","bridge","architecture","playbook","folders","roadmap","video-comparison","native-gallery","family","personal","builder","horizon","closing"}


def validate_deck(value):
    if not isinstance(value, list) or not 1 <= len(value) <= 40:
        raise ValueError("Use between 1 and 40 slides.")
    clean = []
    for slide in value:
        if not isinstance(slide, dict):
            raise ValueError("Each slide needs a title, slide text and script.")
        row = {}
        for field, limit in (("title", 120), ("body", 2500), ("script", 5000), ("cue", 180)):
            text = slide.get(field, "")
            if not isinstance(text, str) or len(text) > limit:
                raise ValueError(f"Slide {field} is too long (maximum {limit} characters).")
            row[field] = text.strip()
        if not row["title"]:
            raise ValueError("Give each slide a title.")
        for field,limit in (("group",80),("section",100),("label",180)):
            if field in slide:
                if not isinstance(slide[field],str) or len(slide[field])>limit:raise ValueError("Invalid slide layout metadata.")
                row[field]=slide[field]
        if "visual" in slide:
            if not isinstance(slide["visual"],str) or slide["visual"] not in VISUALS:raise ValueError("Unknown slide visual.")
            row["visual"]=slide["visual"]
        if "transition" in slide:
            if not isinstance(slide["transition"],str) or slide["transition"] not in TRANSITIONS:raise ValueError("Unknown slide animation.")
            row["transition"]=slide["transition"]
        for field in ("part","parts"):
            if field in slide:
                if not isinstance(slide[field],int) or isinstance(slide[field],bool) or not 0<=slide[field]<=40:raise ValueError("Invalid slide part.")
                row[field]=slide[field]
        if "topic" in slide:
            topic = slide["topic"]
            if type(topic) is not int or topic not in (1, 2, 3):
                raise ValueError("A slide topic must be 1, 2 or 3.")
            row["topic"] = topic
        clean.append(row)
    if sum(len(row[k]) for row in clean for k in ("title","body","script","cue")) > 24000:
        raise ValueError("Keep this deck within 24,000 characters, including scripts.")
    return clean


def tokens(text):
    return re.findall(r"[^\W_]+", text.casefold(), re.UNICODE)


class Tracker:
    """Conservative, incremental next-slide alignment; no automatic backward jumps."""
    def __init__(self, deck, index=0, learned=None):
        self.deck = deck
        self.index = max(0, min(len(deck)-1, index))
        self.window = []
        self.learned = learned or {}

    def reset(self, index):
        self.index = max(0, min(len(self.deck)-1, index))
        self.window = []

    def feed(self, delta):
        # Callers supply the accumulated caption tail, since tokens may split across deltas.
        self.window = tokens(delta)[-90:]
        if self.index + 1 >= len(self.deck):
            return None
        target = self.deck[self.index+1]
        cue = tokens(target["cue"])
        joined = " " + " ".join(self.window) + " "
        learned = tokens(self.learned.get(self.index+1,""))
        if learned:
            if (" " + " ".join(learned) + " ") not in joined:return None
            self.index+=1;self.window=[]
            return {"index":self.index,"reason":"Rehearsed spoken cue matched"}
        exact = len(cue) >= 3 and (" " + " ".join(cue) + " ") in joined
        script = tokens(target["script"])[:45]
        # Find a reasonably long ordered run, allowing small transcription omissions.
        match = SequenceMatcher(None, self.window, script, autojunk=False).find_longest_match()
        matched = script[match.b:match.b+match.size]
        distinctive = len({word for word in matched if len(word)>3}) >= 3
        aligned = match.size >= 7 and distinctive and match.b <= 14
        if exact or aligned:
            self.index += 1
            self.window = []
            return {"index": self.index, "reason": "Opening cue matched" if exact else "Script matched"}
        return None
