"""What happens if a recorded transcript is pasted into the slice-2 pipeline as call notes. Used by the evals and the demo.

Each call becomes one call_note: a mapped speaker whose participant the rep marked as buyer (side_claimed) gets a 'BUYER Name (Title):'
prefix, anyone else 'REP Name:'; unmapped labels keep the recorder label (slice 1 treats those lines as rep-reported). The transcript
text is used as-is: no hash check, no ASR or crosstalk gate. This is the fair 'slice 2 on transcripts' comparator.
"""
from __future__ import annotations


def render_as_notes(calls: dict) -> list[dict]:
    docs = []
    for c in calls.values():
        lines = []
        for u in c["utts"]:
            m = c["labels"].get(u["speaker_label"])
            p = c["participants"].get(m["pids"][0]) if m and m["pids"] else None
            text = " ".join(u["text"].split())
            if p and p.get("side_claimed") == "buyer":
                lines.append(f"BUYER {p['name']} ({p['title'] or 'unknown'}): {text}")
            elif p:
                lines.append(f"REP {p['name']}: {text}")
            else:
                lines.append(f"{u['speaker_label']}: {text}")
        seller = next((p["name"] for p in c["participants"].values() if p.get("side_claimed") == "seller"), "")
        docs.append({"doc_id": c["call_id"], "deal_id": c["deal_id"], "doc_type": "call_note", "date": c["date"], "date_d": c["date_d"], "author_role": "rep",
                     "author_name": seller, "sender_domain": "", "channel": "call", "text": "\n".join(lines)})
    return docs
