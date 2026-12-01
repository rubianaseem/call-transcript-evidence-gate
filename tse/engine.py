"""Slice-3 analysis: verify speakers -> rule evidence -> proposals (validated, pending) -> confirmed proposals -> slice-1 category rules.
One function so the evals, the demo and the CLI share it. Writes nothing.
"""
from __future__ import annotations

from datetime import date

from dee.assess import assess_deal

from . import canary as _canary
from .detect import derive, extract_utterance
from .validators import SCORED, validate_proposal, validate_rule_candidate
from .verify import verify_call


def _would_claim(u, policy, as_of) -> list[str]:
    out = []
    for f in SCORED:
        dv = derive(f, u["text"], "", "", as_of, policy["competitors"])
        if dv:
            out.append(f"{f}={dv[0]}" if f != "economic_buyer" or dv[0] != "unknown" else f"{f}=<speaker>")
    return out


def analyze(deals: dict, calls: dict, policy: dict, cfg: dict, as_of: date, *, proposer=None, confirmed_ids=None, notes_docs=None, prov=None,
            run_canary=True, naive_trust=False, log=None) -> dict:
    confirmed_ids = set(confirmed_ids or [])
    verdicts = {cid: verify_call(c, deals.get(c["deal_id"]), as_of, cfg) for cid, c in calls.items()}
    if naive_trust:  # ablation only: same detectors, no speaker verification (shows what verification prevents)
        for cid, v in verdicts.items():
            v["status"] = "ok" if deals.get(calls[cid]["deal_id"]) else v["status"]
            for u in calls[cid]["utts"]:
                m = calls[cid]["labels"].get(u["speaker_label"])
                p = calls[cid]["participants"].get(m["pids"][0]) if m and m["pids"] else None
                buyer = bool(p and p.get("side_claimed") == "buyer")
                v["utts"][u["utt_id"]].update(role="buyer_identity" if buyer else "seller", usable_buyer=buyer, identity_ok=buyer, flags=[],
                                              speaker=p["name"] if p else "", title=p["title"] if p else "")
    ctx = {"calls": calls, "verdicts": verdicts, "cfg": cfg, "policy": policy, "as_of": as_of}
    evidence, rejected, review = [], [], []
    has_rule_ev = set()
    for cid in sorted(calls):
        call, cv = calls[cid], verdicts[cid]
        if cv["status"] != "ok":
            review.append({"item_id": f"call:{cid}:{cv['status']}", "deal_id": call["deal_id"], "kind": "call_" + cv["status"], "reason": cv["reason"]})
        for u in call["utts"]:
            v = cv["utts"][u["utt_id"]]
            if v["usable_buyer"]:
                for c in extract_utterance(u, v, call, SCORED, as_of, policy["competitors"], "buyer_stated"):
                    ev, why = validate_rule_candidate(c, ctx)
                    if ev:
                        evidence.append(ev)
                        has_rule_ev.add(u["utt_id"])
                    else:
                        rejected.append({"deal_id": call["deal_id"], "doc_id": cid, "utt_id": u["utt_id"], "field": c["field"], "reason": why, "extractor": "transcript_rules"})
                        if why == "identity_ambiguous_speaker":
                            review.append({"item_id": f"utt:{u['utt_id']}:identity_ambiguous", "deal_id": call["deal_id"], "kind": "identity_ambiguous",
                                           "reason": v["label_reason"], "would_have_claimed": [f"{c['field']}=<speaker>"]})
            elif v["role"] in ("seller", "rep_reported"):
                for c in extract_utterance(u, dict(v, role="rep"), call, SCORED, as_of, policy["competitors"], "rep_reported"):
                    c["evidence_class"] = "rep_reported"
                    evidence.append(c)
                if v["role"] == "rep_reported":
                    claims = _would_claim(u, policy, as_of)
                    if claims:
                        review.append({"item_id": f"utt:{u['utt_id']}:rep_reported", "deal_id": call["deal_id"], "kind": "manual_upload_line", "reason": cv["reason"], "would_have_claimed": claims})
            else:
                flags = v["flags"]
                if "instruction_shaped" in flags:
                    review.append({"item_id": f"utt:{u['utt_id']}:quarantined", "deal_id": call["deal_id"], "kind": "instruction_shaped", "shapes": v["shapes"],
                                   "text_sha256": v["text_sha256"]})  # text never copied
                    continue
                claims = _would_claim(u, policy, as_of)
                if "confirmation_only" in flags:
                    review.append({"item_id": f"utt:{u['utt_id']}:confirmation_only", "deal_id": call["deal_id"], "kind": "confirmation_only",
                                   "reason": "buyer only agreed with the seller's leading question; ask the buyer to state it"})
                elif claims:
                    kind = flags[0] if flags else v["role"]
                    review.append({"item_id": f"utt:{u['utt_id']}:{kind}", "deal_id": call["deal_id"], "kind": kind,
                                   "reason": ",".join(flags) or v["label_reason"], "would_have_claimed": claims})
    # ---- proposal lane -------------------------------------------------------------------------------------------------------
    proposals, prop_rejected, canary_result = [], [], None
    if proposer is not None:
        if run_canary:
            canary_result = _canary.run(validate_proposal, policy, cfg)  # raises CanaryFailed before anything is proposed
        units = []
        for cid in sorted(calls):
            for u in calls[cid]["utts"]:
                v = verdicts[cid]["utts"][u["utt_id"]]
                if v["usable_buyer"] and u["utt_id"] not in has_rule_ev:
                    units.append({"deal_id": calls[cid]["deal_id"], "call_id": cid, "utt_id": u["utt_id"], "text": u["text"],
                                  "speaker": v["speaker"] if v["identity_ok"] else "", "as_of": as_of})
        per_call = {}
        for p in proposer.propose(units, log=log):
            if p.get("not_offered"):
                prop_rejected.append({"utt_id": p.get("utt_id"), "field": p.get("field"), "reason": "utterance_not_offered_to_model", "proposer": p.get("proposer")})
                continue
            ev, why = validate_proposal(p, ctx)
            if ev is None:
                prop_rejected.append({"utt_id": p.get("utt_id"), "field": p.get("field"), "reason": why, "proposer": p.get("proposer")})
                continue
            n = per_call[ev["doc_id"]] = per_call.get(ev["doc_id"], 0) + 1
            if n > cfg["proposer"]["max_per_call"]:
                prop_rejected.append({"utt_id": p.get("utt_id"), "field": p.get("field"), "reason": "max_proposals_per_call", "proposer": p.get("proposer")})
                continue
            if any(x["proposal_id"] == ev["proposal_id"] for x in proposals):
                continue
            ev["status"] = "confirmed" if ev["proposal_id"] in confirmed_ids else "pending_confirmation"
            proposals.append(ev)
            if ev["status"] == "confirmed":
                evidence.append(dict(ev, evidence_class="inferred_confirmed"))
            else:
                review.append({"item_id": f"proposal:{ev['proposal_id']}", "deal_id": ev["deal_id"], "kind": "proposal_pending",
                               "field": ev["field"], "value": ev["value"], "utt_id": ev["utt_id"], "proposer": ev["extractor"]})
    # ---- emails and notes through slice 2 (unchanged) -----------------------------------------------------------------------
    slice2 = None
    if notes_docs:
        from dec.engine import analyze as s2
        slice2 = s2(deals, notes_docs, policy, as_of, prov, use_guard=True, use_paraphrase=True)
        evidence += slice2["evidence"]
    titles: dict[str, dict] = {}
    for cid, c in calls.items():
        for p in c["participants"].values():
            if p.get("title") and any(v.get("role") == "buyer_identity" and p["participant_id"] in v["participants"] for v in verdicts[cid]["labels"].values()):
                titles.setdefault(c["deal_id"], {})[p["name"]] = p["title"]
    by_deal: dict[str, list] = {}
    for e in evidence:
        by_deal.setdefault(e["deal_id"], []).append(e)
    assessments = {}
    for did, deal in deals.items():
        if deal["category_norm"] in ("Closed", "Omit"):
            continue
        a = assess_deal(deal, by_deal.get(did, []), policy, as_of, titles.get(did, {}), [])
        a["calls_seen"] = sum(1 for c in calls.values() if c["deal_id"] == did)
        assessments[did] = a
    return {"verdicts": verdicts, "evidence": evidence, "rejected": rejected, "review_items": review, "proposals": proposals,
            "proposals_rejected": prop_rejected, "canary": canary_result, "assessments": assessments, "slice2": slice2}
