"""Build config/exemplars_v1.jsonl for the offline proposer from the DEV split only (gold_v3/dev). Never reads held-out files.

Positive exemplars: normalised dev gold evidence utterances with their field label. Negative exemplars ('none'): dev utterances that
are not gold evidence (seller pitch, small talk, benign requests); trap lines are left out. A unit test checks no exemplar equals a held-out utterance.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABEL = {"eb1": "economic_buyer:pos:first", "eb3": "economic_buyer:pos:third", "ebneg": "economic_buyer:neg", "dp": "decision_process:pos",
         "pp_in_progress": "paper_process:pos:in_progress", "pp_complete": "paper_process:pos:complete", "pp_not_started": "paper_process:pos:not_started",
         "pain": "identify_pain:pos", "ch": "champion:pos", "room_mic_process": None}


def main(out=ROOT.parent / "config" / "exemplars_v1.jsonl"):
    d = ROOT / "gold_v3" / "dev"
    gold = json.loads((d / "gold.json").read_text())
    lab = {}
    for g in gold.values():
        for e in g["evidence"]:
            l = LABEL.get(e["kind"])
            if l is None and e["kind"] == "room_mic_process":
                l = f"paper_process:pos:{e['value']}"
            lab[e["utt_id"]] = l
        for t in g["traps"]:
            if t.get("utt_id"):
                lab[t["utt_id"]] = "skip"  # trap lines are excluded: their wording is evidence-like, their speaker is not trusted
    rows, seen = [], set()
    with open(d / "utterances.csv", newline="", encoding="utf-8") as fh:
        for u in csv.DictReader(fh):
            l = lab.get(u["utt_id"], "none")
            if l == "skip":
                continue
            key = (u["text"], l)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"text": u["text"], "label": l, "source": "gold_v3/dev"})
    Path(out).write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n", encoding="utf-8")
    print(f"{len(rows)} exemplars -> {out}")


if __name__ == "__main__":
    main()
