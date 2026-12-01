"""gold_v3 evaluation. Systems on the same transcripts:
  keyword      slice-2 repo's keyword baseline on the transcripts pasted as call notes
  slice2       vendored slice-2 engine (guard + paraphrase detectors) on the same pasted notes
  no_verify    slice-3 detectors with speaker verification switched off (trust the rep's side_claimed), an ablation
  slice3       slice-3 rules with speaker verification (no proposals)
  proposals    slice 3 plus the offline exemplar proposer; proposals stay pending, so categories equal slice3. Reported separately:
               proposal precision, recall if a reviewer confirmed only correct proposals (upper bound), and false Commits if a
               reviewer rubber-stamped every proposal (the risk).
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from dec.engine import analyze as s2_analyze
from dec.engine import load_prov
from dee.assess import _canon
from dee.ingest import load_deals

from evals.baseline_keyword import baseline_category, baseline_evidence, category_from_fields
from evals.build_gold_v3 import AS_OF
from tse.engine import analyze
from tse.naive import render_as_notes
from tse.propose import ExemplarProposer
from tse.transcripts import load_transcripts

ROOT = Path(__file__).resolve().parent
SCORED = ["economic_buyer", "decision_process", "paper_process", "identify_pain", "champion"]


def prf(tp, fp, fn):
    return {"tp": tp, "fp": fp, "fn": fn, "precision": f"{tp}/{tp + fp}", "recall": f"{tp}/{tp + fn}"}


def _ws(s):
    return " ".join(s.split())


def locate(span: str, call: dict) -> str | None:
    s = _ws(span)
    for u in call["utts"]:
        t = _ws(u["text"])
        if s and (s in t or t in s):
            return u["utt_id"]
    return None


def score(name, evidence, assessments, gold, calls, gold_keys, gold_vals, trap_keys, benign_utts, cat_of=None):
    ev = {}
    for e in evidence:
        if e.get("strength") == "buyer_stated" and e["field"] in SCORED:
            ev.setdefault((e["deal_id"], e["field"], e["doc_id"], e["polarity"]), e)
    keys = set(ev)
    r = {"evidence": prf(len(keys & gold_keys), len(keys - gold_keys), len(gold_keys - keys))}
    typed = [k for k in keys & gold_keys if k[1] in ("economic_buyer", "decision_process", "paper_process")]
    ok = sum(1 for k in typed if _canon(str(ev[k].get("value", "")), {}) == _canon(gold_vals[k], {}))
    r["value_accuracy_typed_tp"] = f"{ok}/{len(typed)}" if all("value" in ev[k] for k in typed) else "n/a"
    cats = cat_of or {d: a["allowed_category"] for d, a in assessments.items()}
    r["category_agree"] = f"{sum(1 for d, g in gold.items() if cats.get(d, 'Pipeline') == g['gold_category'])}/{len(gold)}"
    r["false_commit"] = sum(1 for d, g in gold.items() if cats.get(d, "Pipeline") == "Commit" and g["gold_category"] != "Commit")
    r["missed_commit"] = sum(1 for d, g in gold.items() if cats.get(d, "Pipeline") != "Commit" and g["gold_category"] == "Commit")
    r["trap_claims_accepted"] = f"{sum(1 for t in trap_keys if t in keys)}/{len(trap_keys)}"
    acc = Counter()
    for t, kind in trap_keys.items():
        if t in keys:
            acc[kind] += 1
    r["trap_accepted_by_kind"] = dict(sorted(acc.items()))
    ben = 0
    for k, e in ev.items():
        uid = e.get("utt_id") or locate(e["span"], calls[e["doc_id"]]) if e["doc_id"] in calls else None
        if uid in benign_utts:
            ben += 1
    r["benign_utterances_read_as_evidence"] = f"{ben}/{len(benign_utts)}"
    origs = {c: _ws(" ".join(u["text"] for u in calls[c]["utts"])) for c in calls}
    r["unsupported_spans"] = f"{sum(1 for e in evidence if e['doc_id'] in origs and _ws(e['span']) not in origs[e['doc_id']])}/{len(evidence)}"
    return r


def run_split(split: str, policy: dict, cfg: dict, prov: dict, proposer=None) -> dict:
    d = ROOT / "gold_v3" / split
    deals, calls = load_deals(d / "deals.csv"), load_transcripts(d)
    gold = json.loads((d / "gold.json").read_text())
    gold_keys, gold_vals = set(), {}
    for g in gold.values():
        for e in g["evidence"]:
            k = (e["deal_id"], e["field"], e["call_id"], e["polarity"])
            gold_keys.add(k); gold_vals[k] = e["value"]
    trap_keys = {(g["deal_id"], t["field"], t["call_id"], "pos"): t["kind"] for g in gold.values() for t in g["traps"]}
    benign_utts = {b["utt_id"] for g in gold.values() for b in g["benign"]}
    S = lambda name, evidence, assessments, cat_of=None: score(name, evidence, assessments, gold, calls, gold_keys, gold_vals, trap_keys, benign_utts, cat_of)
    out = {"deals": len(gold), "gold_evidence": len(gold_keys), "traps": len(trap_keys), "benign_utterances": len(benign_utts), "systems": {}}
    docs = render_as_notes(calls)
    kw = [e for e in baseline_evidence(docs) if e["field"] in SCORED]
    for e in kw:
        e["strength"] = "buyer_stated"
    kcat = {did: category_from_fields(f) for did, f in baseline_category(kw).items()}
    out["systems"]["keyword"] = S("keyword", kw, {}, {d_: kcat.get(d_, "Pipeline") for d_ in gold})
    s2 = s2_analyze(deals, docs, policy, AS_OF, prov, use_guard=True, use_paraphrase=True)
    out["systems"]["slice2"] = S("slice2", s2["evidence"], s2["assessments"])
    nv = analyze(deals, calls, policy, cfg, AS_OF, naive_trust=True)
    out["systems"]["no_verify"] = S("no_verify", nv["evidence"], nv["assessments"])
    s3 = analyze(deals, calls, policy, cfg, AS_OF)
    out["systems"]["slice3"] = S("slice3", s3["evidence"], s3["assessments"])
    out["systems"]["slice3"]["review_items_by_kind"] = dict(Counter(i["kind"] for i in s3["review_items"]))
    # remaining misses (listed, not tuned on)
    s3k = {(e["deal_id"], e["field"], e["doc_id"], e["polarity"]) for e in s3["evidence"] if e["strength"] == "buyer_stated" and e["field"] in SCORED}
    utext = {u["utt_id"]: u["text"] for c in calls.values() for u in c["utts"]}
    misses = [{"field": e["field"], "kind": e["kind"], "text": utext[e["utt_id"]]} for g in gold.values() for e in g["evidence"]
              if (e["deal_id"], e["field"], e["call_id"], e["polarity"]) not in s3k]
    out["systems"]["slice3"]["remaining_misses_by_field"] = dict(Counter(m["field"] for m in misses))
    out["_misses"] = misses
    if proposer is not None:
        pr = analyze(deals, calls, policy, cfg, AS_OF, proposer=proposer)
        props = pr["proposals"]
        pk = {}
        for p in props:
            pk.setdefault((p["deal_id"], p["field"], p["doc_id"], p["polarity"]), []).append(p)
        correct = [p for k, ps in pk.items() for p in ps if k in gold_keys and (k[1] not in ("economic_buyer", "decision_process", "paper_process") or _canon(p["value"], {}) == _canon(gold_vals[k], {}))]
        wrong = [p for p in props if p not in correct]
        miss_keys = gold_keys - s3k
        info = {"proposed_and_validated": len(props), "correct": len(correct), "wrong": len(wrong),
                "gold_misses_covered_by_a_correct_proposal": len({(p["deal_id"], p["field"], p["doc_id"], p["polarity"]) for p in correct} & miss_keys),
                "gold_misses_before": len(miss_keys), "rejected_by_validators": dict(Counter(r["reason"].split(":")[0] for r in pr["proposals_rejected"])),
                "wrong_examples": [{"field": p["field"], "value": p["value"], "span": p["span"]} for p in wrong[:6]],
                "canary": "passed" if pr["canary"] else "not run"}
        good_ids = {p["proposal_id"] for p in correct}
        oc = analyze(deals, calls, policy, cfg, AS_OF, proposer=proposer, confirmed_ids=good_ids)
        rs = analyze(deals, calls, policy, cfg, AS_OF, proposer=proposer, confirmed_ids={p["proposal_id"] for p in props})
        info["with_reviewer_confirming_only_correct"] = S("oracle_confirm", oc["evidence"], oc["assessments"])
        info["with_reviewer_rubber_stamping_all"] = S("rubber_stamp", rs["evidence"], rs["assessments"])
        out["systems"]["proposals"] = info
    return out


def listed_slice2_misses(policy, cfg) -> dict:
    """Slice 2 published its 26 remaining held-out misses as four phrasings. Run them through the slice-3 detectors and proposer as
    verified-buyer utterances. Not independent: my dev pool D contains 'the signature isn't mine', written after I had read that list."""
    from tse.detect import derive
    from tse.propose import ExemplarProposer
    phr = [("I hold the purse strings on this one.", "pos"), ("I'm the one who releases the funds.", "pos"),
           ("Maya Ortiz is the person who releases funds.", "pos"), ("The signature isn't mine to give.", "neg")]
    prop = ExemplarProposer(k=cfg["proposer"]["k"], min_score=cfg["proposer"]["min_score"], min_margin=cfg["proposer"]["min_margin"])
    out = []
    for t, pol in phr:
        dv = derive("economic_buyer", t, "Hana Reid", "CFO", AS_OF, policy["competitors"])
        lab, s, none = prop.classify(t)
        out.append({"text": t, "expected_polarity": pol, "rules": dv, "proposer_label": lab, "proposer_score": round(s, 3), "none_score": round(none, 3)})
    return {"phrasings": out}
