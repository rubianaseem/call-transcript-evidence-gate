# AGENTS.md

Instructions for Codex CLI, Cursor, Grok and other coding agents.

- Read `CLAUDE.md` first; the rules there apply to every agent.
- Layout: `tse/` slice-3 code (verify, normalize, detect, validators, propose, canary, engine, review, trace, transcripts, naive), `dec/` vendored slice 2, `dee/` vendored slice 1, `evals/` gold_v3 builder, sets, harness, baseline, failure suite, `config/` transcripts policy, exemplars, approvers and vendored policy, `tests/`.
- Setup: `python3 -m venv .venv && source .venv/bin/activate`. The core needs no packages. `requirements-optional.txt` is only for the Claude path.
- Verify with the five commands in `CLAUDE.md` before you report a change as done.
- You may add detectors in `tse/detect.py` or exemplars in a new versioned file using the dev split only. Report held-out numbers after, never before, and never widen a rule from a held-out miss.
- You may not confirm proposals or approve plans. Reviewers are named humans in `config/approvers.json`; agent-like ids are refused in code.
- Do not touch `evals/gold_v3/heldout`, `dee/`, `dec/` or the vendored configs.
- Do not call real CRMs, meeting platforms, mail systems or paid APIs from tests. Use the scripted fake model.
