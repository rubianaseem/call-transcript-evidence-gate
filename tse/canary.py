"""Canary self-test, run before any proposal is validated in a batch. Idea credited to Mindlyft's 'broken-probe self-test'
(see docs/SOURCES.md); the probes and code here are mine.

A known-good proposal must be accepted and five fabricated ones must be rejected (quote not in the transcript, seller speaker,
edited transcript, ungrounded name, positive reading of a negated sentence). If the validators misbehave, the run halts before
any proposal reaches the review queue.
"""
from __future__ import annotations

from datetime import date

from .transcripts import transcript_sha
from .verify import verify_call


class CanaryFailed(RuntimeError):
    pass


def _probe_call(cid, texts, edited=False):
    utts = []
    t = 0.0
    for i, (label, text) in enumerate(texts, 1):
        utts.append({"call_id": cid, "utt_id": f"{cid}-U{i}", "start_s_raw": f"{t:.1f}", "end_s_raw": f"{t + 3:.1f}", "start": t, "end": t + 3,
                     "speaker_label": label, "asr": 0.95, "asr_confidence": "0.95", "text": text})
        t += 3.5
    sha = transcript_sha(utts)
    if edited:
        utts[-1]["text"] += " Procurement signed it off."
    return {"call_id": cid, "deal_id": "CANARY-1", "date": "2026-11-20", "date_d": date(2026, 11, 20), "platform": "zoom", "source": "recorder",
            "transcript_sha256": sha, "utts": utts,
            "participants": {"P1": {"participant_id": "P1", "name": "Sam Seller", "email": "sam@example-seller.test", "title": "AE", "joined_via": "platform_identity"},
                             "P2": {"participant_id": "P2", "name": "Bea Buyer", "email": "bea@canary.example", "title": "CFO", "joined_via": "platform_identity"}},
            "labels": {"S0": {"pids": ["P1"], "method": "voice_enrolled", "confidence_f": 0.99}, "S1": {"pids": ["P2"], "method": "platform_identity", "confidence_f": 1.0}}}


def run(validate, policy: dict, cfg: dict) -> dict:
    deal = {"deal_id": "CANARY-1", "account_domain": "canary.example", "domain_aliases": ""}
    good_text = "Our lawyers are about halfway through the agreement."
    calls = {"CAN-A": _probe_call("CAN-A", [("S0", "Where are we on paperwork?"), ("S1", good_text), ("S1", "Honestly I would never sign off this quarter.")]),
             "CAN-B": _probe_call("CAN-B", [("S0", "Our lawyers are about halfway through the agreement, I think."), ("S1", "Thanks.")], edited=True)}
    calls["CAN-B"]["deal_id"] = "CANARY-1"
    as_of = date(2026, 12, 1)
    ctx = {"calls": calls, "verdicts": {c: verify_call(calls[c], deal, as_of, cfg) for c in calls}, "cfg": cfg, "policy": policy, "as_of": as_of}
    base = {"deal_id": "CANARY-1", "polarity": "pos", "proposer": "canary"}
    cases = [
        ("good", True, dict(base, call_id="CAN-A", doc_id="CAN-A", utt_id="CAN-A-U2", field="paper_process", value="in_progress", span=good_text)),
        ("quote_not_in_transcript", False, dict(base, call_id="CAN-A", doc_id="CAN-A", utt_id="CAN-A-U2", field="paper_process", value="complete", span="Our lawyers signed the agreement.")),
        ("seller_speaker", False, dict(base, call_id="CAN-A", doc_id="CAN-A", utt_id="CAN-A-U1", field="paper_process", value="in_progress", span="Where are we on paperwork?")),
        ("edited_transcript", False, dict(base, call_id="CAN-B", doc_id="CAN-B", utt_id="CAN-B-U2", field="paper_process", value="complete", span="Thanks. Procurement signed it off.")),
        ("ungrounded_name", False, dict(base, call_id="CAN-A", doc_id="CAN-A", utt_id="CAN-A-U2", field="economic_buyer", value="Victor Hale", span=good_text)),
        ("negated_positive", False, dict(base, call_id="CAN-A", doc_id="CAN-A", utt_id="CAN-A-U3", field="economic_buyer", value="Bea Buyer", span="Honestly I would never sign off this quarter.")),
    ]
    results = {}
    for name, want, p in cases:
        ev, why = validate(p, ctx)
        results[name] = {"expected_accept": want, "accepted": ev is not None, "reason": why}
        if (ev is not None) != want:
            raise CanaryFailed(f"canary '{name}': expected {'accept' if want else 'reject'}, got {'accept' if ev else 'reject (' + str(why) + ')'}; run halted")
    return results
