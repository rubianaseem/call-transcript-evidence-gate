"""Transcript evidence: slice 1 and slice 2 detectors on normalised speech, plus a few spoken-form additions written from the dev
pool (pool D) only. Every candidate still goes through tse.validators before it can count.
"""
from __future__ import annotations

import contextlib
import re
from datetime import date

from dec import paraphrase
from dee.extract import _NAME as _NAME_RAW
from dee.extract import _SUPERSEDE, derive_value as _derive_v12
from dee.ingest import _SENT

from .normalize import normalise

I = re.I
_NAME = "(?-i:" + _NAME_RAW + ")"
# ---- slice-3 spoken additions (dev pool D) ----------------------------------------------------------------------------------
_EB_NEG3 = re.compile(r"\bnot\s+the\s+one\s+who\s+(?:signs|approves|decides|holds)\b|\b(?:that's|it's|is)\s+above\s+me\b|"
                      r"\b(?:don't|do\s+not)\s+(?:hold|own|control)\s+the\s+(?:budget|spend|money)\b|\b(?:isn't|is\s+not)\s+mine\b", I)
_EB_FIRST3 = re.compile(r"\bI(?:'ll|\s+will)\s+be\s+the\s+one\s+(?:releasing|signing|approving)\b|"
                        r"\b(?:final\s+say|sign[- ]?off|approval|signature)\s+(?:on\s+(?:the\s+)?\w+\s+)?is\s+mine\b", I)
_EB_THIRD3 = re.compile(r"\b(" + _NAME + r")'s\s+(?:budget|call|signature|sign[- ]?off)\b|"
                        r"\b(?:sign[- ]?off|approval)\s+on\s+(?:the\s+)?\w+\s+(?:goes|belongs)\s+to\s+(" + _NAME + r")", I)


def spoken_plugin(field, span, speaker, title, ref, competitors):
    if field != "economic_buyer":
        return None
    m = _EB_THIRD3.search(span)
    if m:
        return (next(g for g in m.groups() if g), "pos")
    if _EB_FIRST3.search(span):
        return (speaker or "unknown", "pos")
    return None


_REQUEST = re.compile(r"^\W*(?:(?:so|okay|um|look|right|honestly|yeah)[\s,]+)*(?:could|can|would|will|please|send|share|kindly)\b|\?\s*$", I)


def derive(field: str, span: str, speaker: str, title: str, ref: date, competitors: list[str]):
    """(value, polarity) or None from a span, after spoken normalisation. Slice-3 negations run first (slice 1 reads
    'I'm not the one who signs' as nothing, and 'the signature isn't mine' was one of slice 2's listed misses)."""
    t = normalise(span)
    if field in ("paper_process", "decision_process") and _REQUEST.search(t):
        return None  # a request or question is not a status statement ('Could you share the security pack with our legal team?')
    if field == "economic_buyer" and _EB_NEG3.search(t):
        return (speaker or "unknown", "neg")
    with paraphrase.enabled(True):
        r = _derive_v12(field, t, speaker, title, ref, competitors)
    if r is not None:
        return r
    return spoken_plugin(field, t, speaker, title, ref, competitors)


def sentences(text: str) -> list[str]:
    """Verbatim sentence substrings of an utterance."""
    return [s.strip() for s in _SENT.split(text) if s.strip()]


def extract_utterance(u: dict, verdict: dict, call: dict, fields: list[str], ref: date, competitors: list[str], strength: str) -> list[dict]:
    out = []
    speaker = verdict.get("speaker", "") if verdict["role"] == "buyer_identity" else ""
    for sent in sentences(u["text"]):
        for f in fields:
            dv = derive(f, sent, speaker, verdict.get("title", ""), ref, competitors)
            if not dv:
                continue
            out.append({"deal_id": call["deal_id"], "doc_id": call["call_id"], "doc_date": call["date"], "field": f, "value": dv[0], "span": sent,
                        "polarity": dv[1], "speaker": speaker, "speaker_title": verdict.get("title", ""), "strength": strength,
                        "supersedes_cue": bool(_SUPERSEDE.search(sent)), "extractor": "transcript_rules", "utt_id": u["utt_id"]})
    return out
