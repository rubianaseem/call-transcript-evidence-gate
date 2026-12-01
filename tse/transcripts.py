"""Load recorded call transcripts (calls, participants, speaker map, utterances) from CSV. All data in this repo is synthetic.

Transcript hash contract (what a recorder export would sign): SHA-256 of the compact JSON list of
[utt_id, speaker_label, start_s, end_s, text] rows for one call, in file order, UTF-8, separators (",", ":").
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import date
from pathlib import Path

CALL_COLS = ["call_id", "deal_id", "date", "platform", "source", "transcript_sha256"]
PART_COLS = ["call_id", "participant_id", "name", "email", "title", "joined_via", "side_claimed"]
MAP_COLS = ["call_id", "speaker_label", "participant_ids", "method", "confidence"]
UTT_COLS = ["call_id", "utt_id", "start_s", "end_s", "speaker_label", "asr_confidence", "text"]


class ContractError(ValueError):
    pass


def _read(path, cols):
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        missing = [c for c in cols if c not in (rd.fieldnames or [])]
        if missing:
            raise ContractError(f"{Path(path).name}: missing columns {missing}")
        return [{k: (v if v is not None else "") for k, v in r.items()} for r in rd]


def _f(v, default=None):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def transcript_sha(utts: list[dict]) -> str:
    rows = [[u["utt_id"], u["speaker_label"], u["start_s_raw"], u["end_s_raw"], u["text"]] for u in utts]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def load_transcripts(folder=None, *, calls=None, participants=None, speaker_map=None, utterances=None) -> dict[str, dict]:
    """Return {call_id: call} where call has participants, labels, utts (in file order). Paths default to <folder>/<name>.csv."""
    p = lambda name, given: given or Path(folder) / f"{name}.csv"
    out: dict[str, dict] = {}
    for c in _read(p("calls", calls), CALL_COLS):
        try:
            c["date_d"] = date.fromisoformat(c["date"].strip()[:10])
        except ValueError:
            c["date_d"] = None
        c.update(participants={}, labels={}, utts=[])
        out[c["call_id"]] = c
    for r in _read(p("participants", participants), PART_COLS):
        if r["call_id"] in out:
            out[r["call_id"]]["participants"][r["participant_id"]] = r
    for r in _read(p("speaker_map", speaker_map), MAP_COLS):
        if r["call_id"] in out:
            r["pids"] = [x for x in r["participant_ids"].split(";") if x]
            r["confidence_f"] = _f(r["confidence"], 0.0)
            out[r["call_id"]]["labels"][r["speaker_label"]] = r
    for r in _read(p("utterances", utterances), UTT_COLS):
        if r["call_id"] not in out:
            continue
        r["start_s_raw"], r["end_s_raw"] = r["start_s"], r["end_s"]
        r["start"], r["end"] = _f(r["start_s"], 0.0), _f(r["end_s"], 0.0)
        r["asr"] = _f(r["asr_confidence"], 0.0)
        out[r["call_id"]]["utts"].append(r)
    return out
