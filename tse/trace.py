"""Structured JSONL trace: one line per stage with counts and durations. No utterance text is ever written here."""
from __future__ import annotations

import json
import time
from pathlib import Path


class Trace:
    def __init__(self, path, run_id: str):
        self.path, self.run_id = Path(path), run_id
        self.path.write_text("")
        self._t = time.perf_counter()

    def stage(self, name: str, **counts):
        now = time.perf_counter()
        rec = {"run_id": self.run_id, "stage": name, "ms": round((now - self._t) * 1000, 1), **counts}
        self._t = now
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
        return rec
