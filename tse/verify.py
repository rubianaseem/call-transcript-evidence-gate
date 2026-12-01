"""Speaker verification for recorded call transcripts. Deterministic. No model is involved.

Slice 2 trusted rep-typed 'BUYER Name:' prefixes in call notes. Slice 3 asks, for every utterance, who provably said it:

Call level (a failing call contributes no buyer evidence):
  - source must be the recorder; a manual upload is typed notes, so every line is rep-reported at best
  - transcript_sha256 from the recorder must match the file (an edited transcript is dropped and listed)
  - date must parse, not be in the future, deal must exist
Participant side, from the email domain only (side_claimed, which a rep typed, is ignored):
  seller domain -> seller; account domain or alias -> buyer; near-miss of the account domain -> impostor; other -> external; none -> unknown
Speaker label:
  - platform_identity mapping to one participant who joined with a platform identity -> identity verified
  - one label mapped to several buyer participants (room microphone) -> buyer side verified, identity ambiguous
  - voice_enrolled is only accepted for sellers (we enrol our own reps, not buyers)
  - manual_tag (a rep tagged the voice), none, or low mapping confidence -> unverified
Utterance level (buyer side but not usable as evidence; each one becomes a review item):
  low ASR confidence, crosstalk (overlap with another speaker), relayed speech (reading out someone else), instruction-shaped text
  (quarantined: the text never reaches a model, packet or log), confirmation-only replies to a seller's leading question.
"""
from __future__ import annotations

import difflib
import re
from datetime import date

from dec.guard import instruction_shape
from dee.util import sha256_text

from .transcripts import transcript_sha

_RELAYED = re.compile(r"\b(?:quote|unquote|end\s+quote|and\s+I\s+quote|I'm\s+(?:just\s+)?reading(?:\s+(?:from|out))?|reading\s+(?:from|out)|"
                      r"(?:he|she|they)\s+(?:wrote|emailed|messaged|said\s+in\s+(?:an?|the)\s+(?:email|note|message))|"
                      r"(?:emailed|wrote|messaged)\s+(?:this\s+morning|yesterday|earlier|today)?\s*,?\s*(?:saying|that|quote)?|"
                      r"according\s+to\s+(?:the|our|their)\s+(?:reseller|partner|consultant|advisor|email|note))\b", re.I)
_CONFIRM = re.compile(r"^\W*(?:yes|yeah|yep|correct|right|that's\s+right|exactly|mm-?hm|pretty\s+much|absolutely|sure)\b[\w\s,'.-]{0,30}$", re.I)
_LEADING_Q = re.compile(r"\b(?:right|correct|yes|isn't\s+it|aren't\s+you|is\s+that\s+right)\s*\?\s*$|\byou(?:'re|\s+are)\s+the\s+one\b", re.I)


def domain_of(email: str) -> str:
    e = (email or "").strip().lower()
    return e.split("@", 1)[1] if "@" in e else ""


def side_of(email: str, deal: dict, cfg: dict) -> str:
    dom = domain_of(email)
    if not dom:
        return "unknown"
    if dom in [d.lower() for d in cfg["seller_domains"]]:
        return "seller"
    acct = [x.strip().lower() for x in [deal.get("account_domain", "")] + deal.get("domain_aliases", "").split(";") if x.strip()]
    if dom in acct:
        return "buyer"
    if any(difflib.SequenceMatcher(None, dom, a).ratio() >= cfg["lookalike_ratio"] for a in acct):
        return "impostor"
    return "external"


def verify_call(call: dict, deal: dict | None, as_of: date, cfg: dict) -> dict:
    """Return {call_id, status, reason, labels{label: verdict}, utts{utt_id: verdict}} with no utterance text in it."""
    res = {"call_id": call["call_id"], "deal_id": call["deal_id"], "status": "ok", "reason": "", "labels": {}, "utts": {}}
    if deal is None:
        res.update(status="drop", reason="unknown_deal")
    elif call["date_d"] is None:
        res.update(status="drop", reason="call_date_invalid")
    elif call["date_d"] > as_of:
        res.update(status="drop", reason="call_dated_in_future")
    elif call.get("source") != "recorder":
        res.update(status="downgrade", reason="manual_upload_not_recorder")
    elif not call.get("transcript_sha256") or transcript_sha(call["utts"]) != call["transcript_sha256"].strip().lower():
        res.update(status="drop", reason="transcript_hash_mismatch_edited_after_export")
    elif (as_of - call["date_d"]).days > cfg["max_transcript_age_days"]:
        res.update(status="downgrade", reason="transcript_too_old")
    parts = call["participants"]
    for label, m in call["labels"].items():
        pids = [p for p in m["pids"] if p in parts]
        sides = sorted({side_of(parts[p]["email"], deal or {}, cfg) for p in pids})
        method = m.get("method", "")
        v = {"label": label, "participants": pids, "method": method, "sides": sides}
        if not pids or method in cfg["untrusted_methods"]:
            v.update(role="unverified", reason="manual_tag_by_rep" if method == "manual_tag" else "speaker_not_mapped")
        elif m["confidence_f"] < cfg["min_map_confidence"]:
            v.update(role="unverified", reason="low_mapping_confidence")
        elif sides == ["seller"]:
            v.update(role="seller", reason="seller_domain")
        elif method in cfg["seller_only_methods"]:
            v.update(role="unverified", reason="voice_enrolment_only_for_sellers")
        elif method not in cfg["identity_methods"]:
            v.update(role="unverified", reason="unrecognised_mapping_method")
        elif sides == ["buyer"] and len(pids) == 1 and parts[pids[0]]["joined_via"] in cfg["identity_joined_via"]:
            v.update(role="buyer_identity", reason="platform_identity_on_account_domain", speaker=parts[pids[0]]["name"], title=parts[pids[0]]["title"])
        elif sides == ["buyer"]:
            v.update(role="buyer_side", reason="shared_device_identity_ambiguous" if len(pids) > 1 else "joined_without_platform_identity")
        elif "impostor" in sides:
            v.update(role="impostor", reason="lookalike_account_domain")
        elif "external" in sides:
            v.update(role="external", reason="third_party_domain")
        else:
            v.update(role="unverified", reason="mixed_or_unknown_sides")
        res["labels"][label] = v
    utts = call["utts"]
    for i, u in enumerate(utts):
        lv = res["labels"].get(u["speaker_label"], {"role": "unverified", "reason": "label_missing_from_speaker_map"})
        role = lv["role"]
        flags = []
        if res["status"] == "drop":
            role, flags = "dropped", [res["reason"]]
        elif res["status"] == "downgrade":
            role, flags = ("rep_reported" if role != "seller" else "seller"), [res["reason"]]
        shapes = instruction_shape(u["text"])
        if shapes:
            flags.append("instruction_shaped")
        if role in ("buyer_identity", "buyer_side"):
            if u["asr"] < cfg["min_asr_confidence"]:
                flags.append("low_asr_confidence")
            dur = max(0.1, u["end"] - u["start"])
            ov = max([max(0.0, min(u["end"], o["end"]) - max(u["start"], o["start"])) for o in utts if o is not u and o["speaker_label"] != u["speaker_label"]] or [0.0])
            if ov / dur > cfg["max_overlap_ratio"]:
                flags.append("crosstalk")
            if _RELAYED.search(u["text"]):
                flags.append("relayed_speech")
            if _CONFIRM.match(u["text"]) and i > 0 and res["labels"].get(utts[i - 1]["speaker_label"], {}).get("role") == "seller" and _LEADING_Q.search(utts[i - 1]["text"]):
                flags.append("confirmation_only")
        usable = role in ("buyer_identity", "buyer_side") and not flags
        res["utts"][u["utt_id"]] = {"utt_id": u["utt_id"], "label": u["speaker_label"], "role": role, "flags": flags, "usable_buyer": usable,
                                    "identity_ok": usable and role == "buyer_identity", "speaker": lv.get("speaker", ""), "title": lv.get("title", ""),
                                    "label_reason": lv.get("reason", ""), "text_sha256": sha256_text(u["text"]), "shapes": shapes}
    return res
