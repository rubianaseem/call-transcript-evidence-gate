# Architecture and data contracts

```
calls.csv + participants.csv + speaker_map.csv + utterances.csv     deals.csv     notes.csv (optional; emails and notes)
        |  (recorded-call export: Gong, Zoom, Teams; synthetic here)        |              |
   tse/verify.py   call: recorder source, transcript SHA-256, date, deal      |       slice 2 guard (dec/, vendored)
        |          participant side from email domain (side_claimed ignored) |       provenance tiers + quarantine
        |          label: platform identity | room mic (side only) | unverified
        |          utterance: ASR confidence, crosstalk, relayed, instruction-shaped, confirmation-only
        |          -> speaker_report.json (verdicts and hashes, no text)     |              |
   tse/normalize.py + tse/detect.py   spoken-form detectors on normalised text; span stays the original utterance
        |
   tse/validators.py   verbatim span in a usable buyer utterance, value re-derived, identity fields only from a verified identity
        |
   tse/canary.py   self-test (1 known-good, 5 fabricated probes); halts the batch if a validator misbehaves
        |
   tse/propose.py   ExemplarProposer (offline TF-IDF kNN) or ClaudeProposer (optional) on usable utterances the rules missed
        |          -> validate_proposal -> proposals.json (class "inferred", pending)
        |
   confirm_proposals   named human, proposal ids, bound to SHA-256 of proposals.json, 48h  -> confirmations.jsonl (hash chain)
        |
   dee.assess (vendored slice 1)   category rules; only explicit or inferred_confirmed evidence counts
        |          -> evidence.jsonl, crm_update_plan.json, HubSpot and Salesforce renderings, approval_queue.json
        |
   tse/review.py   review_packet.md + review_bundle.json (SHA-256 of every reviewed file, every input and the slice-3 source and config)
        |
   approve_bundle   named human + full hash + every review item acknowledged + 24h; held items released one by one
        |
   execute_approved   re-verify every hash -> dee.executor (idempotency keys, Retry-After, checkpoint, dead letter) -> LOCAL MOCK CRM
        |
   audit.log + approvals.jsonl + trace.jsonl   (hash chains; names hashed; no utterance text in trace or logs)
```

## Input contracts (all columns required; a missing column is a contract error, not a default)
**calls.csv**: `call_id, deal_id, date, platform, source, transcript_sha256`. `source` is `recorder` or `manual_upload`. `transcript_sha256` comes from the recorder export: SHA-256 of the compact JSON list of `[utt_id, speaker_label, start_s, end_s, text]` rows for the call, in file order, UTF-8, separators `(",", ":")` (see `tse/transcripts.py`).
**participants.csv**: `call_id, participant_id, name, email, title, joined_via, side_claimed`. `joined_via` is `platform_identity`, `dial_in`, `room_device` or `unknown`. `side_claimed` is what a rep typed; it is read only by the no_verify ablation.
**speaker_map.csv**: `call_id, speaker_label, participant_ids, method, confidence`. `participant_ids` is semicolon separated (several ids means a shared microphone). `method` is `platform_identity`, `voice_enrolled` (sellers only), `manual_tag` or `none`.
**utterances.csv**: `call_id, utt_id, start_s, end_s, speaker_label, asr_confidence, text`.
**deals.csv**: slice 1 and 2 columns including `account_domain` and `domain_aliases`.
**notes.csv** (optional): slice 2 contract; handled by slice 2's guard, unchanged.

## Verification rules (config/transcripts.json, version transcripts.v1)
| Level | Check | Result if it fails |
|---|---|---|
| call | source is recorder | downgrade: every line rep-reported |
| call | transcript hash matches the file | drop, listed |
| call | date parses, not in the future, deal exists | drop |
| call | older than 120 days | downgrade |
| participant | email domain: seller domain, account domain or alias, look-alike (ratio 0.8), other, none | seller, buyer, impostor, external, unknown |
| label | `platform_identity` to one buyer who joined with a platform identity | identity verified |
| label | one label, several buyer participants | buyer side only: process fields yes, economic_buyer and champion no |
| label | `voice_enrolled` for a buyer, `manual_tag`, `none`, confidence under 0.85 | unverified |
| utterance | ASR confidence under 0.70, overlap ratio over 0.40, relayed speech, instruction-shaped, reply to a leading question | review item, not evidence |

## Evidence classes
- `explicit`: rules found it in a verified, usable buyer utterance and the validator re-derived the value.
- `inferred`: a proposer suggested it and the validator accepted it. Pending; counts for nothing.
- `inferred_confirmed`: a named human confirmed that proposal id against the current proposals hash. Counts like explicit.
- `rep_reported`: from a downgraded call or a rep; never satisfies a Commit requirement.

## Output contracts
**speaker_report.json**: `schema, run_id, calls[] {call_id, deal_id, status (ok|downgrade|drop), reason, labels{label: verdict}, utts{utt_id: {role, flags, label_reason, text_sha256, shapes}}}`. No utterance text.
**evidence.jsonl**: `deal_id, doc_id, utt_id, field, polarity, value, span, speaker, strength, evidence_class, extractor, doc_date`.
**proposals.json**: `schema, run_id, proposer, proposals[] {proposal_id, deal_id, doc_id, utt_id, field, polarity, value, span, speaker, extractor, proposer_score}`.
**review_bundle.json**: `schema, run_id, as_of, plan_sha256, proposals_sha256, confirmations_used[], files{name: sha256}, inputs{paths, sha256}, source_sha256{tse/*.py, config/*}, review_items[], counts`. `bundle_manifest.json` records the bundle hash the run produced.
**Review item ids**: `call:<call_id>:<drop|downgrade>`, `utt:<utt_id>:<kind>`, plus slice 2 `doc:` and `sentence:` ids for notes and slice 1 held items `<deal_id>:category_change`.

## Proposal lane
The offline `ExemplarProposer` is a nearest-neighbour vote (k=5) over character n-gram TF-IDF vectors of `config/exemplars_v1.jsonl`, built from the dev split only by `evals/build_exemplars.py`. It needs a score of at least 0.25 and a margin of 0.05 over "none", and makes at most 6 proposals per call. `ClaudeProposer` shares the interface; it sends utterances as tagged data, retries with backoff, rate-limits and caches by utterance hash. Neither can change a category on its own.
