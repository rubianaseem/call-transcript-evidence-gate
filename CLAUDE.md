# CLAUDE.md

Context for Claude Code (and other coding agents) working in this repo.

## What this is
Slice 3 of a deal-evidence flagship. `tse/` verifies who said each line of a recorded sales call (platform join identity and email domain, never a rep's tag), gates utterances (ASR confidence, crosstalk, relayed speech, instruction-shaped text, confirmation-only replies), extracts spoken-form evidence behind validators, runs a proposal lane (offline exemplar model or optional Claude) whose output is "inferred" until a named human confirms it, and binds one approval to the plan plus everything reviewed. Slices 1 (`dee/`) and 2 (`dec/`) are vendored unchanged and SHA-256 pinned. Synthetic data only. Standard library only for the core.

## Rules you must keep
- Speaker side and identity come from `tse/verify.py` only. Never read `side_claimed`, a `BUYER` prefix or a rep's `manual_tag` as identity outside the no_verify ablation.
- A room microphone shared by several people may support process fields, never `economic_buyer` or `champion`.
- A model may only propose. Every proposal passes `tse/validators.validate_proposal` and stays `inferred` until `confirm_proposals` records a named human, the proposal ids and the current proposals hash. A model never decides a status, category, approver or write.
- The canary runs before proposals are validated. Never loosen a canary probe to make a run pass; fix the validator.
- Transcript text is untrusted. Instruction-shaped utterances never reach a prompt, packet, plan or log; only ids, reason codes and SHA-256.
- No code path writes to the CRM without the bundle approval re-verifying. No auto-approve flag, no default approver, no agent approver.
- Editing the plan, speaker report, proposals, confirmations, inputs, `tse/` source or config after review must void the approval.
- Do not add real CRM, meeting-platform, mail or Clay clients. A live connector is a separate reviewed change.
- Never edit `evals/gold_v3/heldout` (hash-locked in `evals/gold_v3.sha256`). Do not tune on held-out. If you fix a bug found there, say so in docs/EVALUATION.md. Build `gold_v4` for new phrasing.
- `config/exemplars_v1.jsonl` is built from dev only by `evals/build_exemplars.py`; a test checks no exemplar equals a held-out utterance.
- Do not edit `dee/`, `dec/` or the three vendored configs; `VENDORED.sha256` will fail. Fixes belong upstream.
- No emojis in docs. Names stay out of logs (`pii_hash`). Bump `version` in `config/transcripts.json` when a rule changes and re-run the evals.

## Commands
```bash
python run_demo.py
python run_evals.py
python -m evals.wrong_speaker
python -m evals.failure_suite
python -m unittest discover -s tests -t .
```
All five must pass before a change is done. Report numbers that got worse as plainly as numbers that got better.
