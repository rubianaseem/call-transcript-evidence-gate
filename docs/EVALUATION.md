# Evaluation

All numbers here come from these commands on 3 Dec 2026 (UK time), Python 3.13, no API key, no network:
```bash
python run_evals.py               # writes evals/results.json
python -m evals.wrong_speaker     # regroups the trap counts in results.json
python -m evals.failure_suite
python -m unittest discover -s tests -t .
```
All data is synthetic and I wrote it. These are regression checks of the rules I set, not field accuracy.

## gold_v3
- **dev** (pool D, 114 deals, 329 gold evidence items, 66 trap claims, 49 benign utterances): hand-written spoken sentences with light speech noise.
- **held-out** (pool C, 76 deals, 226 gold evidence items, 44 trap claims, 29 benign utterances): a compositional grammar (opener x core x object x tail) with spoken dates and held-out-only noise (whole-utterance lowercasing, "kind of" and "like" fillers, run-ons, ordinal-word dates).
- 11 trap kinds, 6 per kind on dev and 4 on held-out. Seven are wrong-speaker kinds (manual tag, advisor, look-alike participant, room microphone identity, relayed quote, seller paraphrase plus "yes", crosstalk); the others are edited transcript, manual upload, low ASR confidence and injected text.
- Gold labels come from the builder's own oracle (`evals/build_gold_v3.py`), which does not import `tse/` or `dee/`.

## Order of work (git history)
1. `3c5be3e` (1 Dec 2026, 17:36 UK time): builder, both splits and the held-out SHA-256 lock (`evals/gold_v3.sha256`), before any slice-3 detector, verifier or proposer existed. `run_evals.py` refuses to run if the held-out files change.
2. `d854886` (17:42): an oracle bug found on dev. `pipeline_sparse` deals were labelled Best Case because the oracle's decision-date check ignored a missing decision step. Only `gold.json` categories changed; utterance files are identical; the held-out split was re-locked. The held-out split had not been run.
3. `9cb65ce` (17:49): slice-3 code frozen before the first held-out run.
4. 3 Dec 2026: re-ran everything; no failures, no code changes. I added `evals/wrong_speaker.py` after the held-out run. It is reporting only: it changes no detector, validator, label or score and only regroups trap counts already in `results.json`.

## Systems compared
- **keyword**: slice 2's keyword baseline on the transcripts pasted as call notes.
- **slice2**: the vendored slice-2 engine (guard plus paraphrase detectors) on the same pasted notes.
- **no_verify**: slice-3 detectors with speaker verification switched off (the rep's `side_claimed` is trusted). An ablation.
- **slice3**: slice-3 rules with speaker verification, no proposals.
- **proposals**: slice 3 plus the offline exemplar proposer. Proposals stay pending, so categories equal slice3; I also report two bounds: a reviewer who confirms only correct proposals and a reviewer who rubber-stamps all of them.

## Held-out results
| system | precision | recall | values | category | false Commit | missed Commit | traps accepted | benign read as evidence |
|---|---|---|---|---|---|---|---|---|
| keyword | 119/232 | 119/226 | n/a | 17/76 | 22 | 6 | 28/44 | 11/29 |
| slice2 | 133/150 | 133/226 | 70/78 | 31/76 | 0 | 12 | 13/44 | 6/29 |
| no_verify | 138/151 | 138/226 | 83/83 | 41/76 | 0 | 12 | 13/44 | 0/29 |
| slice3 | 138/138 | 138/226 | 83/83 | 41/76 | 0 | 12 | 0/44 | 0/29 |

Wrong-speaker claims accepted (held-out, 28): keyword 19, slice2 10, no_verify 10, slice3 0.
Evidence spans not found verbatim in the transcript text: keyword 297/297 (not comparable: its spans are whole pasted-note lines including the `BUYER Name (Title):` prefix), slice2 2/181, no_verify 0/182, slice3 0/169.

Proposals (held-out): 22 proposed and validated, 16 correct, 6 wrong; 4 rejected by validators (negation conflict 2, value not grounded 2); canary passed. They cover 16 of the 88 rule misses.
- Reviewer confirms only correct ones (upper bound): recall 154/226, precision 154/154, category 45/76, false Commit 0.
- Reviewer rubber-stamps all: recall 156/226, precision 156/159, category 47/76, false Commit 0.
The 6 wrong proposals are mostly "the contract value is mine to sign" read as paper process complete, and champion phrasing ("banging the drum for this internally") read as economic buyer.

## Dev results (the split I built the detectors on)
| system | precision | recall | category | false Commit | traps accepted |
|---|---|---|---|---|---|
| keyword | 273/467 | 273/329 | 57/114 | 44 | 61/66 |
| slice2 | 293/339 | 293/329 | 82/114 | 21 | 42/66 |
| no_verify | 329/384 | 329/329 | 78/114 | 36 | 55/66 |
| slice3 | 329/329 | 329/329 | 114/114 | 0 | 0/66 |
Wrong-speaker claims accepted (dev, 42): keyword 39, slice2 29, no_verify 36, slice3 0. On dev the rules leave no misses, so the proposer had nothing to propose.

## Where slice 3 does NOT beat the comparison
- **Recall**: 138/226 held-out against 329/329 on dev. My spoken-form detectors fit the way I wrote pool D. It is better than keyword (119/226) and slice 2 (133/226), but 88 items are still missed: economic_buyer 50, identify_pain 20, paper_process 9, decision_process 5, champion 4. Examples: "the purchase rests with Grace Ortiz", "it's Tomas Duarte who authorises the PO", "it's a nightmare every month-end".
- **Versus the no_verify ablation**: identical recall (138/226), category agreement (41/76) and false Commit (0) on held-out. On held-out, verification's measured value is precision (138/138 vs 138/151) and trap rejection (0/44 vs 13/44), not categories. On dev the ablation gave 36 false Commits; on held-out its 13 accepted traps changed no category (false Commit stayed 0). I have not analysed why deal by deal, so I do not claim verification protects categories on held-out.
- **Missed Commit**: 12 on held-out for slice 3 against 6 for keyword. Keyword reaches its 6 by also making 22 false Commits.
- **Category agreement** 41/76 is low. Most disagreements are recall misses that leave a field missing.
- **Proposals** add 16 correct items but 6 wrong ones; a reviewer who confirms without reading lets 3 false items into evidence (156/159).

## slice-2 listed misses probe
Slice 2 published its remaining misses as four phrasings. Run as verified buyer utterances: the rules read none of the three positives; the proposer labelled all three as economic_buyer (scores 0.208, 0.458, 0.328) and "The signature isn't mine to give." as economic_buyer negative (0.163); the rules also read that one as negative. Not independent: my dev pool contains "the signature isn't mine", written after I had read that list. 0.208 and 0.163 are below the proposer's 0.25 minimum score (`tse/propose.py`), so in a run those two would not become proposals.

## Failure suite and tests
`python -m evals.failure_suite`: 32/32 scenarios pass (approval refusals, edits after approval, stale inputs, expiry, log tamper, proposal confirmation, retry after 429, crash and resume without duplicates, stale CRM value to dead letter, Claude path with a scripted fake: retry, validate, cache, fabricated output rejected, garbage output degrades to rules, rate limit; canary halting a broken validator, zero-width injection, one-character edit, voice enrolment for buyers, low mapping confidence, future-dated call, missing column, deterministic replay, full demo flow, vendored files unchanged).
`python -m unittest discover -s tests -t .`: 24 tests pass.

## Caveats
- Same author for both pools, the oracle and the detectors; the held-out pool uses a different generation method but not a different mind.
- The noise operators in `tse/normalize.py` were written knowing what kinds of noise the held-out generator uses.
- No real calls, no real diarisation errors, no real ASR confidence distribution.
- The Claude proposer was never run against the real API.
