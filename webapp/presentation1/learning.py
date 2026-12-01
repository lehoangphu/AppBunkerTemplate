"""Rehearsal cues are deck-bound data, never timing-based commands or model instructions."""
import hashlib
import json
import re
from .deck import tokens

def deck_key(deck):
    rows=[[s["title"],s["body"],s["script"],s["cue"],s.get("group",""),s.get("part",0)] for s in deck]
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def profile_cues(value,deck):
    if not isinstance(value,dict) or value.get("version")!=1 or value.get("deckKey")!=deck_key(deck):return {}
    cues=value.get("cues")
    if not isinstance(cues,list) or len(cues)>40:return {}
    result={}
    seen=set()
    for cue in cues:
        if not isinstance(cue,dict):return {}
        index,anchor=cue.get("index"),cue.get("anchor")
        if not isinstance(index,int) or isinstance(index,bool) or not 1<=index<len(deck) or index in result:return {}
        if not isinstance(anchor,str) or len(anchor)>240 or re.search(r'\bhey[\s,!.-]+co[\s-]*pilot\b',anchor,re.I):return {}
        words=tokens(anchor)
        if not 4<=len(words)<=20 or len({word for word in words if len(word)>3})<2:return {}
        normalized=" ".join(words)
        if normalized in seen:return {}
        seen.add(normalized)
        result[index]=normalized
    return result


def transcript_plan(value, deck):
    if not isinstance(value, dict) or value.get("deckKey") != deck_key(deck):
        return []
    rows = value.get("rows")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 120:
        return []
    result = []
    has_topic = False
    for row in rows:
        if not isinstance(row, dict):
            return []
        if row.get("kind") == "topic":
            cue = row.get("cue")
            if not isinstance(cue, str) or len(cue) > 240 or not 4 <= len(tokens(cue)) <= 20:
                return []
            result.append(tokens(cue))
            has_topic = True
        elif row.get("kind") == "slide":
            index = row.get("index")
            if not has_topic or type(index) is not int or not 0 <= index < len(deck):
                return []
            result.append(index)
            has_topic = False
        else:
            return []
    return result if any(type(row) is int for row in result) else []
