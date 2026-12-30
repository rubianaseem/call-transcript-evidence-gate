This project now lives in [forecast-evidence-and-commit-control](https://github.com/rubianaseem/forecast-evidence-and-commit-control/tree/main/03-call-transcript-evidence-gate). This repository is archived and kept for history.

# Call Transcript Evidence Gate

**Checks who actually said each line of a recorded sales call before it can count as buyer evidence for a Commit call, and lets a model suggest missed readings that only count after a named person confirms them.**

Built by Rubia Naseem, GTM Engineer (12+ yrs CRM/RevOps, HubSpot & Salesforce).

Status: tested locally on synthetic data. Slice 3 of my Revenue Operations flagship; slices 1 and 2 are vendored unchanged and SHA-256 pinned. Mock CRM; Claude path tested with a scripted fake model only.

## The problem

Slice 2 trusted a "BUYER Name:" prefix a rep typed. On a recorded call, a rep-tagged dial-in voice, an advisor, a look-alike domain, a shared room microphone or a buyer saying "yes" to the seller's sentence can all look like the economic buyer.

Victoria Schoffel at [kiolo](https://kiolo.com/en/blog/ai-forecast-accuracy-call-transcripts-pipeline-metrics-en/) says to "Measure whether those terms are correct and whether each statement is assigned to the right speaker." The [Call Karma team on DEV](https://dev.to/callkarma/dont-trust-the-paragraph-validating-ai-call-summaries-against-the-transcript-in-python-1a9f) writes: "A matching quote is necessary, not sufficient." Patterns only; nothing copied ([docs/SOURCES.md](docs/SOURCES.md)).

## What it does

- **Speaker verification** from the platform join identity and email domain, never the rep's tag. Look-alike domains are impostors; room microphones never support identity fields.
- **Transcript integrity**: a recorder-hash mismatch drops the call; manual uploads are rep-reported.
- **Utterance gates**: low ASR confidence, crosstalk, relayed speech, instruction-shaped text and "yes" to a leading question become review items. Spoken-form detectors sit behind slice 1's verbatim-quote validators.
- **Proposal lane**: an offline exemplar model (or optional Claude) suggests missed readings; they count only after a named human confirms them. A canary self-test halts the batch if the validators misbehave.
- **One approval** of the SHA-256 of the plan plus everything the reviewer saw.

## Where each step runs

1. **GitHub** stores the code, configs, synthetic transcripts and the gold_v3 sets.
2. **Your terminal** (Terminal or the Cursor terminal) runs `agent.py` on deals and transcript CSVs. No API key needed.
3. **Optional Claude** runs only through this code, with `ANTHROPIC_API_KEY` and `--claude`, behind the same validators.
4. **In HubSpot or Salesforce**, a person reads `review_packet.md` and applies the reviewed plan through their own process.
5. **The agent performs no real CRM writes.** It writes files and a local mock CRM only.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # standard library only
python run_demo.py                # end to end on synthetic data
python run_evals.py               # gold_v3 evaluation
python -m evals.wrong_speaker     # wrong-speaker acceptance from the same results
python -m evals.failure_suite     # 32 failure and attack scenarios
python -m unittest discover -s tests -t .
```

## Example output (run_demo.py excerpt, synthetic data)

```
  D-9102: rep called Commit    evidence supports Pipeline  (EB missing, DP missing, PP missing)
  D-9105: rep called Commit    evidence supports Pipeline  (EB missing, DP missing, PP missing)
== 2. Same transcripts pasted into slice 2 as call notes (no speaker verification)
  D-9102: slice 2 would allow Commit
  D-9105: slice 2 would allow Commit
REFUSED: 'grok-bot' looks like an agent, model or service identity; only a named human can approve
REFUSED: 17 review items not acknowledged (first: call:D-9102-C1:drop); read review_packet.md first
```

## Measured results (gold_v3 held-out, synthetic, reproducible)

76 deals, 226 evidence items, 44 trap claims (28 wrong-speaker), hash-locked before slice-3 code existed:

| | keyword | no_verify ablation | slice 3 |
|---|---|---|---|
| Evidence precision | 119/232 | 138/151 | 138/138 |
| Evidence recall | 119/226 | 138/226 | 138/226 |
| Category agreement | 17/76 | 41/76 | 41/76 |
| False Commit | 22 | 0 | 0 |
| Trap claims accepted | 28/44 | 13/44 | 0/44 |
| Wrong-speaker claims accepted | 19/28 | 10/28 | 0/28 |

Where it does not win: verification adds nothing to recall or category agreement over the ablation. Recall is 138/226 (dev 329/329), so my detectors fit my dev phrasing; 50 of 88 misses are economic-buyer phrasings. Proposals covered 16 misses and made 6 wrong ones. I wrote both pools. See [docs/EVALUATION.md](docs/EVALUATION.md).

## Guardrails and human in the loop

- Named humans only; agent identities are refused; full hash; 24 hour approval, 48 hour confirmation expiry.
- Editing anything reviewed (plan, speaker report, proposals, inputs, code, config) voids the approval.
- Every review item must be acknowledged; category changes are held items. No auto-approve flag.
- Instruction-shaped text never reaches a model, packet or log.

## How this runs today (and what production would add)

Implemented and tested locally: everything above, on synthetic transcripts, a mock CRM and a fixed demo clock. Proposed only: Gong, Zoom or Teams connectors, a live Claude run, a CRM write connector. Nothing is integrated with a real tenant or production-proven. Production needs signed recorder exports, real join identities, a labelled sample of real calls, recording-consent review and monitoring. See [docs/DETAILS.md](docs/DETAILS.md).

## More

- [deal-evidence-engine](https://github.com/rubianaseem/deal-evidence-engine) (slice 1) and [commit-evidence-calibration-guard](https://github.com/rubianaseem/commit-evidence-calibration-guard) (slice 2)
- [SETUP.md](SETUP.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/EVALUATION.md](docs/EVALUATION.md), [docs/DETAILS.md](docs/DETAILS.md), [docs/SOURCES.md](docs/SOURCES.md)
