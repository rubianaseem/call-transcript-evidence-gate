"""Held-out lock for gold_v3. run_evals.py and the tests refuse to run if the held-out files change."""
from __future__ import annotations

from pathlib import Path

from evals.build_gold_v3 import folder_hash

ROOT = Path(__file__).resolve().parent


def heldout_hash_ok() -> tuple[bool, str]:
    want = (ROOT / "gold_v3.sha256").read_text().split()[0]
    got = folder_hash(ROOT / "gold_v3" / "heldout")
    return got == want, got
