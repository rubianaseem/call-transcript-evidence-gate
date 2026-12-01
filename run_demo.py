"""End-to-end demo on the synthetic sample. No API key, no network; writes only under outputs/demo/.

  python run_demo.py
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

from dec.engine import analyze as slice2  # noqa: E402
from dec.engine import load_prov  # noqa: E402
from dee.ingest import load_deals  # noqa: E402
from dee.util import read_json  # noqa: E402
from tse.naive import render_as_notes  # noqa: E402
from tse.transcripts import load_transcripts  # noqa: E402

import agent  # noqa: E402

OUT = "outputs/demo"


def step(t):
    print(f"\n== {t}")


def main() -> int:
    if Path(OUT).exists():
        shutil.rmtree(OUT)  # the demo's own output folder only
    step("1. Run: verify speakers, extract quotes, propose readings, build plan and review bundle (offline exemplar proposer)")
    agent.main(["run", "--out", OUT])
    b = read_json(f"{OUT}/review_bundle.json")
    for line in open(f"{OUT}/deal_assessments.csv").read().splitlines()[1:]:
        d = line.split(",")
        print(f"  {d[0]}: rep called {d[1]:<9} evidence supports {d[2]:<9} (EB {d[4]}, DP {d[5]}, PP {d[6]})")

    step("2. Same transcripts pasted into slice 2 as call notes (no speaker verification)")
    deals = load_deals("sample_deals.csv")
    calls = load_transcripts(calls="sample_calls.csv", participants="sample_participants.csv", speaker_map="sample_speaker_map.csv", utterances="sample_utterances.csv")
    s2 = slice2(deals, render_as_notes(calls), read_json("config/policy.json"), agent.AS_OF, load_prov(), use_guard=True, use_paraphrase=True)
    for did, a in sorted(s2["assessments"].items()):
        print(f"  {did}: slice 2 would allow {a['allowed_category']}")

    step("3. A bot tries to confirm the model proposal; then a named human confirms it by id and hash")
    props = read_json(f"{OUT}/proposals.json")["proposals"]
    for p in props:
        print(f"  proposal {p['proposal_id']}: {p['deal_id']} {p['field']}={p['value']} from \"{p['span']}\" ({p['extractor']})")
    ids = ",".join(p["proposal_id"] for p in props)
    agent.main(["confirm", "--out", OUT, "--approver", "grok-bot", "--proposals-sha", b["proposals_sha256"], "--ids", ids])
    agent.main(["confirm", "--out", OUT, "--approver", "rubia", "--proposals-sha", b["proposals_sha256"], "--ids", ids])
    agent.main(["run", "--out", OUT])
    b = read_json(f"{OUT}/review_bundle.json")
    held = ",".join(h["item_id"] for h in read_json(f"{OUT}/approval_queue.json")["held"])
    sha = read_json(f"{OUT}/bundle_manifest.json")["bundle_sha256"]

    step("4. Approval attempts: an agent identity, a wrong hash, no acknowledgements, then a named human")
    agent.main(["approve", "--out", OUT, "--approver", "claude", "--sha", sha, "--ack-all"])
    agent.main(["approve", "--out", OUT, "--approver", "rubia", "--sha", "0" * 64, "--ack-all"])
    agent.main(["approve", "--out", OUT, "--approver", "rubia", "--sha", sha])
    agent.main(["approve", "--out", OUT, "--approver", "rubia", "--sha", sha, "--ack-all", "--held", held])

    step("5. Execute on the local mock CRM, then execute again (idempotent)")
    agent.main(["execute", "--out", OUT])
    agent.main(["execute", "--out", OUT])
    print(f"\nOutputs in {OUT}/: review_packet.md, speaker_report.json, proposals.json, evidence.jsonl, review_queue.json, crm_update_plan.json, audit.log, trace.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
