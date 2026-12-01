"""Deterministic validators for transcript evidence. Rule candidates and model proposals both pass through here.

Rule candidates (validate_rule_candidate): call ok, utterance exists and is usable buyer speech, span verbatim in that utterance,
field known, value and polarity re-derived from the span by tse.detect.derive, identity fields only from a verified identity.

Model proposals (validate_proposal): the same provenance checks, plus grounding the model cannot talk its way past:
  span is at least N words and verbatim in the cited utterance (no tidying, no ellipsis); if the rules can read the span, the rules'
  value wins; economic buyer values are the verified speaker (first person) or a name that appears in the span and is not a seller;
  a negation in the span blocks a positive reading; decision dates must parse out of the span and not precede the call; paper-process
  proposals must name a paper party or document, and 'not started' needs a negation; champion needs a verified identity.
An accepted proposal is class 'inferred': it can support a forecast category only after a named human confirms it (tse.review).
"""
from __future__ import annotations

import re
from datetime import date

from dee.extract import parse_dates
from dee.util import sha256_text

from .detect import derive
from .normalize import normalise

SCORED = ["economic_buyer", "decision_process", "paper_process", "identify_pain", "champion"]
PP_STATUSES = {"in_progress", "complete", "not_started"}
_NEGATION = re.compile(r"\b(?:not|never|no\s+one|nobody|n't|can't|cannot|won't|don't|isn't|aren't|haven't|hasn't|yet\s+to|above\s+me)\b|n't\b", re.I)
_FIRST_PERSON = re.compile(r"\b(?:I|me|my|mine|myself)\b|\bI'(?:m|ll|ve|d)\b")
_NAME_IN_SPAN = re.compile(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\b")
_PP_TOPIC = re.compile(r"\b(?:legal|lawyers?|counsel|attorneys?|procurement|purchasing|contracts?|agreement|paperwork|msa|dpa|redlines?|infosec|security|"
                       r"vendor\s+(?:form|onboarding|registration)|purchase\s+order|PO|order\s+form)\b", re.I)
_STOP_NAMES = {"Yeah", "Look", "Okay", "So", "Honestly", "Right", "Um", "The", "It", "Our", "We", "Nobody", "Legal", "Procurement", "Board", "Leadership",
               "Thanks", "Sorry", "Yes", "Well", "And", "But", "That", "This", "There", "Infosec", "Security"}


def _ctx_utt(ctx, call_id, utt_id):
    call = ctx["calls"].get(call_id)
    if call is None:
        return None, None, None, "unknown_call"
    u = next((x for x in call["utts"] if x["utt_id"] == utt_id), None)
    if u is None:
        return call, None, None, "unknown_utterance"
    return call, u, ctx["verdicts"][call_id]["utts"].get(utt_id), None


def _common(c: dict, ctx: dict, min_words: int = 1):
    call, u, v, why = _ctx_utt(ctx, c.get("doc_id") or c.get("call_id"), c.get("utt_id"))
    if why:
        return None, why
    if call["deal_id"] != c.get("deal_id"):
        return None, "call_belongs_to_other_deal"
    cv = ctx["verdicts"][call["call_id"]]
    if cv["status"] != "ok":
        return None, f"call_{cv['status']}:{cv['reason']}"
    if not v["usable_buyer"]:
        return None, "speaker_not_verified_buyer:" + (",".join(v["flags"]) or v["role"])
    if c.get("field") not in SCORED:
        return None, "unknown_field"
    if c.get("polarity") not in ("pos", "neg"):
        return None, "bad_polarity"
    span = c.get("span")
    if not isinstance(span, str) or not span.strip():
        return None, "empty_span"
    span = span.strip()
    if span not in u["text"]:
        return None, "span_not_verbatim_in_utterance"
    if len(span) > 600:
        return None, "span_too_long"
    if len(span.split()) < min_words:
        return None, "span_too_short"
    val = str(c.get("value", ""))
    if len(val) > ctx["policy"]["max_field_chars"] or any(ord(ch) < 32 for ch in val):
        return None, "bad_value"
    return (call, u, v, span), None


def _evidence(call, u, v, span, field, value, polarity, extractor, cls):
    from dee.extract import _SUPERSEDE
    return {"deal_id": call["deal_id"], "doc_id": call["call_id"], "doc_date": call["date"], "field": field, "value": str(value), "span": span,
            "polarity": polarity, "speaker": v["speaker"], "speaker_title": v["title"], "strength": "buyer_stated", "supersedes_cue": bool(_SUPERSEDE.search(span)),
            "extractor": extractor, "utt_id": u["utt_id"], "transcript_sha256": call["transcript_sha256"], "speaker_role": v["role"], "evidence_class": cls}


def validate_rule_candidate(c: dict, ctx: dict):
    got, why = _common(c, ctx)
    if why:
        return None, why
    call, u, v, span = got
    speaker = v["speaker"] if v["identity_ok"] else ""
    dv = derive(c["field"], span, speaker, v["title"], ctx["as_of"], ctx["policy"]["competitors"])
    if dv is None:
        return None, "span_does_not_support_field"
    if str(dv[0]).lower() != str(c.get("value", "")).lower() or dv[1] != c["polarity"]:
        return None, "value_not_supported_by_span"
    if c["field"] in ctx["cfg"]["identity_fields"] and dv[0] in ("", "unknown"):
        return None, "identity_ambiguous_speaker"
    return _evidence(call, u, v, span, c["field"], dv[0], dv[1], "transcript_rules", "explicit"), None


def validate_proposal(p: dict, ctx: dict):
    got, why = _common(p, ctx, ctx["cfg"]["proposal_min_words"])
    if why:
        return None, why
    call, u, v, span = got
    field, pol, val = p["field"], p["polarity"], str(p.get("value", "")).strip()
    norm = normalise(span)
    speaker = v["speaker"] if v["identity_ok"] else ""
    rules = derive(field, span, speaker, v["title"], ctx["as_of"], ctx["policy"]["competitors"])
    if rules is not None:
        if str(rules[0]).lower() != val.lower() or rules[1] != pol:
            return None, "rules_read_span_differently"
        return None, "already_rule_evidence"
    neg = bool(_NEGATION.search(norm))
    if field == "economic_buyer":
        if pol == "pos" and neg:
            return None, "negation_conflict"
        if pol == "neg" and not neg:
            return None, "negative_without_negation"
        names = [n for n in _NAME_IN_SPAN.findall(span) if n.split()[0] not in _STOP_NAMES]
        sellers = {p_["name"] for p_ in call["participants"].values() if p_["email"].lower().endswith(tuple("@" + d for d in ctx["cfg"]["seller_domains"]))}
        if val and val in names and val != v["speaker"]:
            if val in sellers:
                return None, "value_is_seller"
            if pol == "neg":
                return None, "negative_must_be_speaker"
        elif _FIRST_PERSON.search(norm):
            if not v["identity_ok"]:
                return None, "identity_ambiguous_speaker"
            if val != v["speaker"]:
                return None, "value_not_grounded"
        else:
            return None, "value_not_grounded"
    elif field == "decision_process":
        if pol != "pos" or neg:
            return None, "negation_conflict" if neg else "bad_polarity"
        ds = [d.isoformat() for d in parse_dates(norm, ctx["as_of"])]
        if val not in ds:
            return None, "date_not_in_span"
        if date.fromisoformat(val) < call["date_d"]:
            return None, "date_before_call"
    elif field == "paper_process":
        if pol != "pos" or val not in PP_STATUSES:
            return None, "bad_value"
        if not _PP_TOPIC.search(norm):
            return None, "no_paper_party_in_span"
        if (val == "not_started") != neg:
            return None, "status_negation_mismatch"
    elif field == "identify_pain":
        if pol != "pos" or val != "pain":
            return None, "bad_value"
    elif field == "champion":
        if pol != "pos" or not v["identity_ok"] or val != v["speaker"]:
            return None, "identity_ambiguous_speaker" if not v["identity_ok"] else "value_not_grounded"
    pid = sha256_text("|".join([call["call_id"], u["utt_id"], field, pol, val, span]))[:12]
    ev = _evidence(call, u, v, span, field, val, pol, "proposal:" + str(p.get("proposer", "unknown")), "inferred")
    ev.update(proposal_id=pid, proposer_score=p.get("score"))
    return ev, None
