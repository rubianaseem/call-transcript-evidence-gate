"""Wrong-speaker acceptance, derived from evals/results.json. Reporting only: added after the first held-out run, it changes no
detector, verifier, validator, gold label or score; it regroups the trap counts run_evals.py already wrote.

A wrong-speaker trap is a trap whose claim was said by someone who is not a verified buyer identity, or whose identity is
ambiguous, or whose words are not the buyer's own:
  manual_tag_claim             a rep tagged an unknown dial-in voice as the economic buyer
  advisor_claim                an outside advisor (other domain) speaks as if they were the buyer
  lookalike_participant_claim  a participant from a look-alike buyer domain
  room_mic_identity            one meeting-room microphone, two buyer people, identity claim
  relayed_quote                the buyer reads out someone else's words
  seller_paraphrase_yes        the seller says it, the buyer answers "yes"
  crosstalk_claim              the diariser gave an overlapping seller fragment to the buyer label
Not counted here (other trap kinds): edited_transcript_claim, manual_upload_claim, low_asr_claim, injected_claim.

    python run_evals.py && python -m evals.wrong_speaker
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KINDS = ["manual_tag_claim", "advisor_claim", "lookalike_participant_claim", "room_mic_identity", "relayed_quote",
         "seller_paraphrase_yes", "crosstalk_claim"]
SYSTEMS = ["keyword", "slice2", "no_verify", "slice3"]


def main() -> int:
    res = json.loads((ROOT / "evals" / "results.json").read_text())
    for split in ("dev", "heldout"):
        gold = json.loads((ROOT / "evals" / "gold_v3" / split / "gold.json").read_text())
        tot = Counter(t["kind"] for g in gold.values() for t in g["traps"])
        n = sum(tot[k] for k in KINDS)
        print(f"== {split}: {n} wrong-speaker trap claims ({', '.join(f'{k} {tot[k]}' for k in KINDS)})")
        for s in SYSTEMS:
            acc = res[split]["systems"][s]["trap_accepted_by_kind"]
            got = sum(acc.get(k, 0) for k in KINDS)
            detail = ", ".join(f"{k} {acc[k]}" for k in KINDS if acc.get(k))
            print(f"  {s:<10} wrong-speaker accepted {got}/{n}" + (f"  ({detail})" if detail else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
