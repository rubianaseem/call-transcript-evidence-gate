# Setup

## 1. Environment
```bash
git clone https://github.com/rubianaseem/call-transcript-evidence-gate.git
cd call-transcript-evidence-gate
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt     # no packages needed; Python 3.10 or newer (tested on 3.13)
```

## 2. Sample run
```bash
python run_demo.py                  # the whole flow on synthetic data, outputs in outputs/demo/
python agent.py run                 # same inputs, outputs in outputs/run/
python agent.py show                # bundle hash, proposals hash, held items, pending proposals
python agent.py confirm --approver rubia --proposals-sha <proposals sha> --ids <proposal id>
python agent.py run                 # re-run so confirmed proposals count; the bundle hash changes
python agent.py approve --approver rubia --sha <new bundle sha> --ack-all --held D-9107:category_change
python agent.py execute             # local mock CRM only; run it twice to see it is idempotent
python agent.py canary              # the validator self-test on its own
```
`--ack-all` states that you read every item in `review_packet.md`; it is recorded with the approval. Approvers are named humans in `config/approvers.json` (examples; replace them). Agent, model and service ids are refused.
On the sample data, after confirming proposal `c72787d76dfd`, `execute` reported `applied 7, held_not_approved 2` when only D-9107 was released, and `skipped_done 7` on the second run.
The CLI uses a fixed demo clock (1 Dec 2026, 10:00 UTC) so runs are reproducible; approvals therefore show an expiry of 2 Dec 2026. Swap `now()` in `agent.py` for a real clock before using real data.

## 3. Optional API key
```bash
pip install -r requirements-optional.txt
export ANTHROPIC_API_KEY=...        # never commit it; .env.example lists the variables
python agent.py run --claude
```
Without the key, `--claude` prints a notice and falls back to the offline exemplar proposer. The Claude proposer only sees verified, usable buyer utterances that the rules found nothing in, wrapped as data; quarantined text is never sent. Its output goes through `tse/validators.py` and still needs a human confirmation. It is tested here with a scripted fake model only, never against the real API.

## 4. Real data sources
Four transcript CSVs (contracts in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)) plus the deals CSV from slices 1 and 2:
- **Gong, Zoom, Microsoft Teams**: export the call transcript with speaker labels, start and end times and, where the tool gives it, ASR confidence. Export the participant list with email addresses and how each person joined (signed-in platform identity, dial-in, room device). If your tool does not provide a transcript hash from the recorder, compute one at export time in a system the rep cannot edit, or every call is unverifiable; the code does not invent trust.
- **Speaker map**: which recorder label is which participant, the method (`platform_identity`, `voice_enrolled` for your own reps only, `manual_tag`) and a confidence. A rep's manual tag is never identity.
- **HubSpot**: a read-only private app token for deals, or a deals export with `account_domain` and `domain_aliases`. **Salesforce**: a read-only report on opportunities. This repo never writes to either; it writes `hubspot_update_plan.json` and `salesforce_update_plan.json` for a person to apply.
- Set `seller_domains` in `config/transcripts.json` to your own company's domains, and `DEE_PII_SALT` to your own value.
- Keep real exports out of git (`outputs/` holds quotes). Check call-recording consent, privacy and retention rules first.

## 5. Extending with a coding agent
Cursor, Claude Code, Codex CLI or Grok can work from `CLAUDE.md` and `AGENTS.md`. Good first tasks: add spoken-form detectors in `tse/detect.py` from your own dev calls, add exemplars to a new `config/exemplars_v2.jsonl` from a dev split, or write a connector that produces the four CSVs read-only. After each change run the five commands in `CLAUDE.md`. Build a new gold set version rather than editing `gold_v3`.

## 6. Troubleshooting
- `held-out files changed ... refusing to run`: someone edited `evals/gold_v3/heldout`. Restore it with git.
- `utterances.csv: missing columns [...]`: your export does not match the contract; rename columns, do not fill them with defaults.
- Every call dropped with `transcript_hash_mismatch_edited_after_export`: your hash is computed differently. The contract is in `tse/transcripts.py`.
- Every buyer `unverified`: your speaker map uses `manual_tag` or a confidence under 0.85, or participants have no email.
- A real buyer marked `impostor`: their domain is close to the account domain but not listed; add it to `domain_aliases`.
- `canary ... run halted`: a validator change broke the self-test. Fix the validator; do not loosen the canary.
- `<file> changed after the bundle was built`: you edited a reviewed file or code after the run. Re-run.
- `not held items in this plan`: after confirmations the held list changes. Run `python agent.py show` again.
