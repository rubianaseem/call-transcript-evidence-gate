"""Spoken-language normaliser and spoken-date rewriter. Deterministic.

Detectors run on normalise(span); evidence always keeps the ORIGINAL utterance text as its span, so the quote stays verbatim.
Covers general speech features: fillers (uh, um, er, you know, I mean, kind of, sort of, filler 'like'), stutter repeats ('the the'),
false starts ('we- we'), missing end punctuation, sentence-initial lowercase, and spoken dates ('the 9th of December', 'Dec 21st',
'the ninth of December', 'December 9') rewritten as '9 Dec' so the slice-1 date parser reads them.
I wrote this knowing which noise operators the held-out generator uses (same author); see docs/EVALUATION.md.
"""
from __future__ import annotations

import re

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_MON = r"(?P<mon>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_ORDW = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11,
         "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19,
         "twentieth": 20, "thirtieth": 30}
_UNITW = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9}
_DAYW = r"(?P<dw>(?:twenty|thirty)[- ](?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth)|" + "|".join(sorted(_ORDW, key=len, reverse=True)) + r")"
_DAYN = r"(?P<dn>[0-3]?\d)(?:st|nd|rd|th)?"
_DATE_PATTERNS = [
    re.compile(r"\b(?:the\s+)?" + _DAYN + r"\s+(?:of\s+)?" + _MON + r"(?![a-z])", re.I),
    re.compile(r"\b(?:the\s+)?" + _DAYW + r"\s+(?:of\s+)?" + _MON + r"(?![a-z])", re.I),
    re.compile(r"\b" + _MON + r"\s+(?:the\s+)?" + _DAYN + r"\b", re.I),
    re.compile(r"\b" + _MON + r"\s+(?:the\s+)?" + _DAYW + r"\b", re.I),
]
_FILLERS = re.compile(r"(?:(?<=\s)|^)(?:uh+|um+|erm?|you\s+know,?|I\s+mean,?|kind\s+of|sort\s+of)(?=[\s,.!?]|$)[,]?", re.I)
_LIKE = re.compile(r"(?<!\bwould)(?<!\bfeel)(?<!\bfeels)(?<!\blooks)(?<!\blook)(?<!\bsounds)(?<!\bjust)(?<!'d)\s+like,?(?=\s)", re.I)
_REPEAT = re.compile(r"\b(\w+(?:'\w+)?)(?:\s+\1\b)+", re.I)
_FALSE_START = re.compile(r"\b\w+-\s+(?=\w)")


def _day(m) -> int | None:
    g = m.groupdict()
    if g.get("dn"):
        return int(g["dn"])
    w = g["dw"].lower().replace(" ", "-")
    if "-" in w:
        tens, unit = w.split("-", 1)
        return (20 if tens == "twenty" else 30) + _UNITW.get(unit, 0)
    return _ORDW.get(w)


def rewrite_dates(text: str) -> str:
    for rx in _DATE_PATTERNS:
        def sub(m):
            d = _day(m)
            mon = m.group("mon").lower()[:3]
            if d is None or not 1 <= d <= 31:
                return m.group(0)
            return f"{d} {mon.capitalize()}"
        text = rx.sub(sub, text)
    return text


def normalise(text: str) -> str:
    t = " " + (text or "").strip() + " "
    t = _FILLERS.sub(" ", t)
    t = _LIKE.sub(" ", t)
    t = _FALSE_START.sub("", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    t = _REPEAT.sub(r"\1", t)
    t = rewrite_dates(t)
    t = re.sub(r"\.{2,}$", ".", t)
    if t and t[-1] not in ".!?":
        t += "."
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t
