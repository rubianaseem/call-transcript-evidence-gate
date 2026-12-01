"""CLI. Offline by default; nothing here writes outside outputs/<run>/ and the local mock CRM file.

  python agent.py run      [--deals sample_deals.csv --transcripts . --prefix sample_ --notes sample_notes.csv --out outputs/run --claude]
  python agent.py show     [--out outputs/run]                       # bundle hash, proposals hash, review items, held items
  python agent.py confirm  --approver rubia --proposals-sha <sha> --ids <id,id>   # a named human confirms specific proposals
  python agent.py approve  --approver rubia --sha <bundle sha> --ack-all [--held D-9101:category_change,...]
  python agent.py execute  [--out outputs/run]                       # mock CRM only, after every hash re-verifies
  python agent.py canary                                             # run the validator self-test on its own
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dee.approval import ApprovalError  # noqa: E402
from dee.crm_mock import MockCRM  # noqa: E402
from dee.ingest import load_deals  # noqa: E402
from dee.llm import get_client  # noqa: E402
from dee.util import read_json  # noqa: E402
from tse import canary  # noqa: E402
from tse.propose import ClaudeProposer, ExemplarProposer  # noqa: E402
from tse.review import approve_bundle, confirm_proposals, execute_approved, run_pipeline  # noqa: E402
from tse.validators import validate_proposal  # noqa: E402

AS_OF = date(2026, 12, 1)


def now():
    return datetime(AS_OF.year, AS_OF.month, AS_OF.day, 10, 0, tzinfo=timezone.utc)


def make_proposer(use_claude: bool, out: Path):
    if use_claude:
        client = get_client()
        if client is None:
            print("--claude given but ANTHROPIC_API_KEY is not set (or the anthropic package is missing): using the offline exemplar proposer")
        else:
            return ClaudeProposer(client, cache_path=out / "proposal_cache.json")
    pc = read_json("config/transcripts.json")["proposer"]
    return ExemplarProposer(k=pc["k"], min_score=pc["min_score"], min_margin=pc["min_margin"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "show", "confirm", "approve", "execute", "canary"])
    ap.add_argument("--deals", default="sample_deals.csv")
    ap.add_argument("--transcripts", default=".")
    ap.add_argument("--prefix", default="sample_")
    ap.add_argument("--notes", default="sample_notes.csv")
    ap.add_argument("--out", default="outputs/run")
    ap.add_argument("--claude", action="store_true")
    ap.add_argument("--approver", default="")
    ap.add_argument("--sha", default="")
    ap.add_argument("--proposals-sha", default="")
    ap.add_argument("--ids", default="")
    ap.add_argument("--held", default="")
    ap.add_argument("--ack-all", action="store_true", help="acknowledge every review item; only after reading review_packet.md")
    a = ap.parse_args(argv)
    out = Path(a.out)
    approvers = read_json("config/approvers.json")
    try:
        if a.cmd == "run":
            r = run_pipeline(a.deals, a.transcripts, out, AS_OF, prefix=a.prefix, notes_path=a.notes or None, proposer=make_proposer(a.claude, out), now=now())
            c = r["bundle"]["counts"]
            print(f"{r['run_id']}  buyer evidence={c['evidence_buyer_stated']}  proposals pending={c['proposals_pending']} confirmed={c['proposals_confirmed']}  "
                  f"review items={c['review_items']}  held category changes={c['held_category_changes']}")
            print(f"bundle sha256    {r['bundle_sha256']}\nproposals sha256 {r['proposals_sha256']}\npacket: {out / 'review_packet.md'}")
        elif a.cmd == "show":
            b = read_json(out / "review_bundle.json")
            print(json.dumps({"bundle_sha256": read_json(out / "bundle_manifest.json")["bundle_sha256"], "proposals_sha256": b["proposals_sha256"], "counts": b["counts"],
                              "held": [h["item_id"] for h in read_json(out / "approval_queue.json")["held"]],
                              "proposals": [(p["proposal_id"], p["deal_id"], p["field"], p["value"]) for p in read_json(out / "proposals.json")["proposals"]]}, indent=1))
        elif a.cmd == "confirm":
            rec = confirm_proposals(out, a.proposals_sha, a.approver, [x for x in a.ids.split(",") if x], now(), approvers)
            print(f"confirmed {rec['proposal_ids']} by {rec['approver_name']}; re-run `python agent.py run` so they count")
        elif a.cmd == "approve":
            b = read_json(out / "review_bundle.json")
            ack = [i["item_id"] for i in b["review_items"]] if a.ack_all else []
            rec = approve_bundle(out, a.sha, a.approver, now(), approvers, held_items=[x for x in a.held.split(",") if x], acknowledge=ack)
            print(f"approved by {rec['approver_name']} until {rec['expires_at']} ({rec['items_acknowledged']} review items acknowledged)")
        elif a.cmd == "execute":
            m = read_json(out / "review_bundle.json")
            crm = MockCRM(out / "crm_state.json", seed_deals=load_deals(m["inputs"]["paths"]["deals"]))
            stats = execute_approved(out, crm, now(), sleep=lambda s: None)
            print(f"mock CRM: {stats}")
        elif a.cmd == "canary":
            print(json.dumps(canary.run(validate_proposal, read_json("config/policy.json"), read_json("config/transcripts.json")), indent=1))
    except (ApprovalError, canary.CanaryFailed) as exc:
        print(f"REFUSED: {exc}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
