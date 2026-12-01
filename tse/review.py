"""Run -> review packet + bundle -> (optional) named-human proposal confirmation -> bundle-bound approval -> execute on the LOCAL MOCK CRM.

Two human gates, both enforced in code:
  1. confirm_proposals: a named human confirms specific model proposals by id, bound to the SHA-256 of proposals.json. Only confirmed
     proposals can support a forecast category. 48-hour expiry. Agents, models and services are refused.
  2. approve_bundle: a named human approves review_bundle.json by its full SHA-256 after acknowledging every review item. The bundle
     pins the plan, its HubSpot and Salesforce renderings, the speaker report, proposals, confirmations, every input file and the slice-3
     source and config. Editing any of them voids the approval. 24-hour expiry. Slice 1's plan approval (held items) is recorded too.
There is no auto-approve flag. execute_approved re-verifies everything, then hands the plan to slice 1's idempotent executor.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dee.approval import ApprovalError, approve as approve_plan, is_agent
from dee.audit import AuditLog, verify
from dee.executor import execute as execute_plan
from dee.ingest import load_deals, load_docs
from dee.plan import build_plans
from dee.util import canonical_json, iso, parse_dt, read_json, sha256_file, sha256_text, write_json

from .engine import analyze
from .trace import Trace
from .transcripts import load_transcripts

ROOT = Path(__file__).resolve().parent.parent
BUNDLE_FILES = ["crm_update_plan.json", "hubspot_update_plan.json", "salesforce_update_plan.json", "speaker_report.json", "proposals.json",
                "evidence.jsonl", "review_queue.json", "review_packet.md"]
SOURCE_FILES = ["tse/verify.py", "tse/detect.py", "tse/normalize.py", "tse/validators.py", "tse/propose.py", "tse/engine.py", "tse/review.py", "tse/canary.py",
                "config/policy.json", "config/transcripts.json", "config/exemplars_v1.jsonl", "config/provenance.json"]
INPUTS = ["calls", "participants", "speaker_map", "utterances"]


def _now(as_of: date) -> datetime:
    return datetime(as_of.year, as_of.month, as_of.day, 9, 0, tzinfo=timezone.utc)


def load_confirmations(out: Path, proposals_sha: str, now: datetime, approvers: dict) -> tuple[set, list]:
    p = out / "confirmations.jsonl"
    if not p.exists():
        return set(), []
    ok, why = verify(p)
    if not ok:
        raise ApprovalError(f"confirmations log failed its hash chain: {why}")
    ids, used = set(), []
    for r in (json.loads(x) for x in p.read_text().splitlines() if x.strip()):
        if r.get("event") != "proposals_confirmed" or r.get("proposals_sha256") != proposals_sha:
            continue
        exp = parse_dt(r.get("expires_at"))
        if exp is None or now > exp or is_agent(r.get("approver", ""), approvers.get("blocked_identities", [])) or r.get("approver") not in approvers.get("approvers", {}):
            continue
        ids |= set(r["proposal_ids"])
        used.append(r["hash"])
    return ids, used


def run_pipeline(deals_path, transcripts_dir, out_dir, as_of: date, *, prefix="", notes_path=None, proposer=None, now: datetime | None = None,
                 policy_path="config/policy.json", cfg_path="config/transcripts.json", prov_path="config/provenance.json", approvers_path="config/approvers.json") -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    now = now or _now(as_of)
    for stale in ("bundle_approvals.jsonl", "approvals.jsonl", "review_bundle.json", "bundle_manifest.json", "checkpoint.json", "audit.log"):
        if (out / stale).exists():
            (out / stale).unlink()  # a new run is a new bundle; old approvals never carry over (only this run's own folder is touched)
    policy, cfg, prov, approvers = read_json(policy_path), read_json(cfg_path), read_json(prov_path), read_json(approvers_path)
    inputs = {n: str(Path(transcripts_dir) / f"{prefix}{n}.csv") for n in INPUTS}
    deals, calls = load_deals(deals_path), load_transcripts(**inputs)
    notes = load_docs(notes_path) if notes_path else None
    in_sha = {"deals": sha256_file(deals_path), **{n: sha256_file(p) for n, p in inputs.items()}}
    if notes_path:
        in_sha["notes"] = sha256_file(notes_path)
    run_id = "run-" + sha256_text(canonical_json(in_sha) + as_of.isoformat())[:12]
    audit = AuditLog(out / "audit.log", clock=lambda: now)
    trace = Trace(out / "trace.jsonl", run_id)
    log = lambda rec: audit.append({"event": rec.pop("event", "log"), **rec})
    res = analyze(deals, calls, policy, cfg, as_of, proposer=proposer, notes_docs=notes, prov=prov, log=log)
    props = sorted(res["proposals"], key=lambda p: p["proposal_id"])
    prop_doc = {"schema": "call-transcript-evidence-gate/proposals/v1", "run_id": run_id, "proposer": getattr(proposer, "name", None),
                "proposals": [{k: p[k] for k in ("proposal_id", "deal_id", "doc_id", "utt_id", "field", "value", "polarity", "span", "speaker", "extractor", "proposer_score")} for p in props]}
    write_json(out / "proposals.json", prop_doc)
    psha = sha256_file(out / "proposals.json")
    confirmed, used = load_confirmations(out, psha, now, approvers)
    if confirmed:
        res = analyze(deals, calls, policy, cfg, as_of, proposer=proposer, confirmed_ids=confirmed, notes_docs=notes, prov=prov, log=log)
    trace.stage("verify", calls=len(calls), by_status={s: sum(1 for v in res["verdicts"].values() if v["status"] == s) for s in ("ok", "downgrade", "drop")})
    trace.stage("extract_validate", evidence=len(res["evidence"]), rejected=len(res["rejected"]))
    trace.stage("proposals", validated=len(props), rejected=len(res["proposals_rejected"]), confirmed=len(confirmed), canary="passed" if res["canary"] else "not run")
    for v in res["verdicts"].values():
        if v["status"] != "ok":
            audit.append({"event": f"call_{v['status']}", "call_id": v["call_id"], "reason": v["reason"]})
    for it in res["review_items"]:
        if it["kind"] == "instruction_shaped":
            audit.append({"event": "utterance_quarantined", "item_id": it["item_id"], "shapes": it["shapes"], "text_sha256": it["text_sha256"]})
    for e in res["evidence"]:
        if e.get("strength") == "buyer_stated":
            audit.append({"event": "evidence_accepted", "deal_id": e["deal_id"], "doc_id": e["doc_id"], "field": e["field"], "class": e.get("evidence_class", "explicit"),
                          "span_sha256": sha256_text(e["span"])})
    write_json(out / "speaker_report.json", {"schema": "call-transcript-evidence-gate/speaker_report/v1", "run_id": run_id,
                                             "calls": [{k: v[k] for k in ("call_id", "deal_id", "status", "reason", "labels")} | {"utts": list(v["utts"].values())} for v in res["verdicts"].values()]})
    with open(out / "evidence.jsonl", "w", encoding="utf-8") as fh:
        for e in sorted(res["evidence"], key=lambda e: (e["deal_id"], e["doc_id"], e.get("utt_id", ""), e["field"])):
            fh.write(json.dumps({k: e.get(k) for k in ("deal_id", "doc_id", "utt_id", "doc_date", "field", "value", "polarity", "span", "speaker", "strength", "extractor", "evidence_class")}, sort_keys=True) + "\n")
    write_json(out / "review_queue.json", {"run_id": run_id, "items": res["review_items"]})
    a = res["assessments"]
    with open(out / "deal_assessments.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["deal_id", "called_category", "allowed_category", "change", "economic_buyer", "decision_process", "paper_process", "why"])
        for did, x in sorted(a.items()):
            f = x["fields"]
            w.writerow([did, x["called_category"], x["allowed_category"], x["change"], f["economic_buyer"]["status"], f["decision_process"]["status"], f["paper_process"]["status"], " | ".join(x["why"])])
    plans = build_plans(deals, a, [e for e in res["evidence"]], policy, deals_path, inputs["utterances"], as_of)
    write_json(out / "crm_update_plan.json", plans["canonical"])
    write_json(out / "hubspot_update_plan.json", plans["hubspot"])
    write_json(out / "salesforce_update_plan.json", plans["salesforce"])
    write_json(out / "approval_queue.json", plans["queue"])
    (out / "review_packet.md").write_text(_packet(deals, res, plans, props, confirmed, as_of), encoding="utf-8")
    manifest = {"run_id": run_id, "as_of": as_of.isoformat(), "plan_sha256": sha256_file(out / "crm_update_plan.json"),
                "hubspot_plan_sha256": sha256_file(out / "hubspot_update_plan.json"), "salesforce_plan_sha256": sha256_file(out / "salesforce_update_plan.json"),
                "deals_sha256": in_sha["deals"], "notes_sha256": in_sha["utterances"], "inputs_sha256": in_sha}
    write_json(out / "manifest.json", manifest)
    items = sorted({i["item_id"] for i in res["review_items"]})
    files = {f: sha256_file(out / f) for f in BUNDLE_FILES}
    if (out / "confirmations.jsonl").exists():
        files["confirmations.jsonl"] = sha256_file(out / "confirmations.jsonl")
    bundle = {"schema": "call-transcript-evidence-gate/review_bundle/v1", "run_id": run_id, "as_of": as_of.isoformat(), "plan_sha256": manifest["plan_sha256"],
              "proposals_sha256": psha, "confirmations_used": used, "files": files, "inputs": {"paths": {"deals": str(deals_path), **inputs, **({"notes": str(notes_path)} if notes_path else {})}, "sha256": in_sha},
              "source_sha256": {f: sha256_file(ROOT / f) for f in SOURCE_FILES}, "review_items": [{"item_id": i} for i in items],
              "counts": {"evidence_buyer_stated": sum(1 for e in res["evidence"] if e.get("strength") == "buyer_stated"), "proposals_pending": len(props) - len(confirmed & {p["proposal_id"] for p in props}),
                         "proposals_confirmed": len(confirmed & {p["proposal_id"] for p in props}), "review_items": len(items), "held_category_changes": len(plans["queue"]["held"])}}
    write_json(out / "review_bundle.json", bundle)
    bsha = sha256_file(out / "review_bundle.json")
    write_json(out / "bundle_manifest.json", {"run_id": run_id, "bundle_sha256": bsha})
    trace.stage("plan_bundle", ops=len(plans["canonical"]["ops"]), held=len(plans["queue"]["held"]), review_items=len(items), bundle_sha256=bsha)
    return {"run_id": run_id, "bundle_sha256": bsha, "proposals_sha256": psha, "res": res, "plans": plans, "bundle": bundle}


def _packet(deals, res, plans, props, confirmed, as_of) -> str:
    L = ["# Call-transcript evidence review packet", "", f"As of {as_of.isoformat()}. All data in this repo is synthetic. Nothing below has been written to a CRM.",
         "Quotes are verbatim from recorder-verified transcripts. Quarantined lines are shown only as ids and hashes.", ""]
    held = {h["deal_id"]: h for h in plans["queue"]["held"]}
    for did, a in sorted(res["assessments"].items()):
        L.append(f"## {did} {deals[did].get('deal_name', '')}: rep called {a['called_category']}, evidence supports {a['allowed_category']}" + (" (held: category change needs a manager)" if did in held else ""))
        for f in ("economic_buyer", "decision_process", "paper_process"):
            fa = a["fields"][f]
            L.append(f"- {f}: {fa['status']}" + (f" = {fa['value']}" if fa.get("value") else ""))
        for e in res["evidence"]:
            if e["deal_id"] == did and e.get("strength") == "buyer_stated" and e["field"] in ("economic_buyer", "decision_process", "paper_process"):
                L.append(f"  - \"{e['span']}\" ({e.get('speaker') or 'buyer side'}, {e['doc_id']} {e.get('utt_id', '')}, {e.get('evidence_class', 'explicit')})")
        for p in props:
            if p["deal_id"] == did:
                L.append(f"- PROPOSAL {p['proposal_id']} [{'confirmed' if p['proposal_id'] in confirmed else 'needs a named human to confirm'}]: {p['field']}={p['value']} from \"{p['span']}\" ({p['extractor']})")
        for it in res["review_items"]:
            if it["deal_id"] == did and not it["item_id"].startswith("proposal:"):
                extra = f" would have claimed {', '.join(it['would_have_claimed'])}" if it.get("would_have_claimed") else ""
                L.append(f"- REVIEW {it['item_id']}: {it.get('reason') or it['kind']}{extra}")
        L.append("")
    return "\n".join(L)


def _check_files(out: Path, bundle: dict) -> None:
    for f, h in bundle["files"].items():
        if not (out / f).exists() or sha256_file(out / f) != h:
            raise ApprovalError(f"{f} changed after the bundle was built; re-run instead of editing outputs")
    for name, path in bundle["inputs"]["paths"].items():
        if sha256_file(path) != bundle["inputs"]["sha256"][name]:
            raise ApprovalError(f"stale input: {name} changed since the bundle was built; re-run")
    for f, h in bundle["source_sha256"].items():
        if sha256_file(ROOT / f) != h:
            raise ApprovalError(f"{f} changed since this bundle was built (code and policy are part of what was approved); re-run")


def _human(approver_id: str, approvers: dict) -> dict:
    if is_agent(approver_id, approvers.get("blocked_identities", [])):
        raise ApprovalError(f"'{approver_id}' looks like an agent, model or service identity; only a named human can approve")
    who = approvers.get("approvers", {}).get(approver_id)
    if not who:
        raise ApprovalError(f"unknown approver '{approver_id}'; approvers are named humans in config/approvers.json")
    return who


def confirm_proposals(out_dir, proposals_sha: str, approver_id: str, proposal_ids: list[str], now: datetime, approvers: dict) -> dict:
    out = Path(out_dir)
    who = _human(approver_id, approvers)
    if not re.fullmatch(r"[0-9a-f]{64}", proposals_sha or ""):
        raise ApprovalError("confirmation needs the full 64-character SHA-256 of proposals.json")
    if sha256_file(out / "proposals.json") != proposals_sha or read_json(out / "review_bundle.json")["proposals_sha256"] != proposals_sha:
        raise ApprovalError("hash does not match proposals.json from this run; review the current proposals")
    known = {p["proposal_id"] for p in read_json(out / "proposals.json")["proposals"]}
    ids = sorted(set(proposal_ids))
    if not ids:
        raise ApprovalError("name the proposal ids you confirm; there is no confirm-all")
    bad = [i for i in ids if i not in known]
    if bad:
        raise ApprovalError(f"not proposals in this run: {', '.join(bad)}")
    log = AuditLog(out / "confirmations.jsonl", clock=lambda: now)
    return log.append({"event": "proposals_confirmed", "proposals_sha256": proposals_sha, "proposal_ids": ids, "approver": approver_id, "approver_name": who["name"],
                       "expires_at": iso(now + timedelta(hours=approvers.get("confirmation_ttl_hours", 48)))})


def approve_bundle(out_dir, sha256: str, approver_id: str, now: datetime, approvers: dict, *, held_items=None, acknowledge=None) -> dict:
    out = Path(out_dir)
    who = _human(approver_id, approvers)
    if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
        raise ApprovalError("approval needs the full 64-character SHA-256 printed by `python agent.py show`")
    current = sha256_file(out / "review_bundle.json")
    if sha256 != current:
        raise ApprovalError("hash does not match review_bundle.json on disk; review the current bundle and use its hash")
    if current != read_json(out / "bundle_manifest.json")["bundle_sha256"]:
        raise ApprovalError("review_bundle.json differs from what this run generated; re-run instead of editing outputs")
    bundle = read_json(out / "review_bundle.json")
    _check_files(out, bundle)
    need, ack = {i["item_id"] for i in bundle["review_items"]}, set(acknowledge or [])
    if need - ack:
        raise ApprovalError(f"{len(need - ack)} review items not acknowledged (first: {sorted(need - ack)[0]}); read review_packet.md first")
    if ack - need:
        raise ApprovalError(f"acknowledged items that are not in this bundle: {sorted(ack - need)[:3]}")
    rec_plan = approve_plan(out, bundle["plan_sha256"], approver_id, now, approvers, held_items)
    log = AuditLog(out / "bundle_approvals.jsonl", clock=lambda: now)
    return log.append({"event": "bundle_approved", "bundle_sha256": sha256, "plan_sha256": bundle["plan_sha256"], "approver": approver_id, "approver_name": who["name"],
                       "items_acknowledged": len(ack), "held_items_approved": sorted(set(held_items or [])), "expires_at": rec_plan["expires_at"]})


def verify_bundle_approval(out_dir, now: datetime) -> dict:
    out = Path(out_dir)
    p = out / "bundle_approvals.jsonl"
    if not p.exists():
        raise ApprovalError("no approval on record: nothing is written without a named human approving the bundle hash")
    ok, msg = verify(p)
    if not ok:
        raise ApprovalError(f"approval log failed its hash chain: {msg}")
    cur = sha256_file(out / "review_bundle.json")
    mine = [r for r in (json.loads(x) for x in p.read_text().splitlines() if x.strip()) if r.get("bundle_sha256") == cur]
    if not mine:
        raise ApprovalError("review_bundle.json changed after approval (or was never approved); approval is void")
    exp = parse_dt(mine[-1]["expires_at"])
    if exp is None or now > exp:
        raise ApprovalError(f"approval expired at {mine[-1]['expires_at']}; approve again")
    _check_files(out, read_json(out / "review_bundle.json"))
    return mine[-1]


def execute_approved(out_dir, crm, now: datetime, **kw) -> dict:
    out = Path(out_dir)
    verify_bundle_approval(out, now)  # raises before any write
    b = read_json(out / "review_bundle.json")
    return execute_plan(out, crm, now, snapshot_paths=(b["inputs"]["paths"]["deals"], b["inputs"]["paths"]["utterances"]), **kw)
