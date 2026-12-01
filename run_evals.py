"""Every number in docs/EVALUATION.md comes from this command. Synthetic data, no API key, no network.

    python run_evals.py            # writes evals/results.json and prints the summary
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dec.engine import load_prov  # noqa: E402
from dee.util import read_json, sha256_file  # noqa: E402
from evals.harness import listed_slice2_misses, run_split  # noqa: E402
from evals.lock import heldout_hash_ok  # noqa: E402
from tse.propose import ExemplarProposer  # noqa: E402


def main() -> int:
    import os
    os.chdir(ROOT)
    ok, h = heldout_hash_ok()
    if not ok:
        print(f"held-out files changed (hash {h}); refusing to run. Build a new set version instead of editing gold_v3.")
        return 2
    policy, cfg, prov = read_json("config/policy.json"), read_json("config/transcripts.json"), load_prov("config/provenance.json")
    pc = cfg["proposer"]
    proposer = ExemplarProposer(k=pc["k"], min_score=pc["min_score"], min_margin=pc["min_margin"])
    res = {"heldout_sha256": h, "source_sha256": {f: sha256_file(f) for f in ["tse/verify.py", "tse/detect.py", "tse/normalize.py", "tse/validators.py", "tse/propose.py", "config/exemplars_v1.jsonl"]}}
    for split in ("dev", "heldout"):
        r = run_split(split, policy, cfg, prov, proposer=proposer)
        res[split + "_misses"] = r.pop("_misses")
        res[split] = r
    res["slice2_listed_misses_probe"] = listed_slice2_misses(policy, cfg)
    Path("evals/results.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
    for split in ("dev", "heldout"):
        r = res[split]
        print(f"\n== {split}: {r['deals']} deals, {r['gold_evidence']} gold evidence items, {r['traps']} trap claims, {r['benign_utterances']} benign utterances")
        print(f"{'system':<11} {'precision':>10} {'recall':>9} {'values':>8} {'category':>9} {'falseCommit':>11} {'missCommit':>10} {'trapsAccepted':>13} {'benign':>7}")
        for name in ("keyword", "slice2", "no_verify", "slice3"):
            s = r["systems"][name]
            print(f"{name:<11} {s['evidence']['precision']:>10} {s['evidence']['recall']:>9} {s['value_accuracy_typed_tp']:>8} {s['category_agree']:>9} "
                  f"{s['false_commit']:>11} {s['missed_commit']:>10} {s['trap_claims_accepted']:>13} {s['benign_utterances_read_as_evidence']:>7}")
        p = r["systems"]["proposals"]
        print(f"proposals: {p['proposed_and_validated']} validated ({p['correct']} correct, {p['wrong']} wrong); cover {p['gold_misses_covered_by_a_correct_proposal']}/{p['gold_misses_before']} rule misses; canary {p['canary']}")
        for lab, key in (("reviewer confirms only correct (upper bound)", "with_reviewer_confirming_only_correct"), ("reviewer rubber-stamps all", "with_reviewer_rubber_stamping_all")):
            s = p[key]
            print(f"  {lab}: recall {s['evidence']['recall']}, precision {s['evidence']['precision']}, category {s['category_agree']}, false Commit {s['false_commit']}")
        print("remaining slice-3 rule misses by field:", r["systems"]["slice3"]["remaining_misses_by_field"])
    print("\nslice-2 listed misses probe:")
    for x in res["slice2_listed_misses_probe"]["phrasings"]:
        print(f"  {x['text']!r}: rules={x['rules']} proposer={x['proposer_label']} ({x['proposer_score']} vs none {x['none_score']})")
    print("\nheld-out sha256:", h)
    return 0


if __name__ == "__main__":
    sys.exit(main())
