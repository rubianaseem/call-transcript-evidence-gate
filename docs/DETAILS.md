# Details

## API-cost assumptions
I have no access to any Anthropic account, billing or usage data, so I do not report spend. The default path makes no API calls and costs nothing: the offline exemplar proposer runs locally. If you pass `--claude` with a key, the model is called only for usable, verified buyer utterances that the rules found nothing in, at most 6 per call, and results are cached by utterance hash, so re-runs and resumes do not call it again. Estimate your own cost as: utterances sent per run x (average characters / 4 + a few hundred prompt tokens) input tokens, plus a short JSON answer per utterance, at your own plan's price. Check your provider's pricing page; do not rely on a figure from this repo.

## Stack-swap table
| Piece here | Swap for | What stays |
|---|---|---|
| Transcript CSVs | Gong, Zoom or Microsoft Teams transcript and participant exports, read-only | the four column contracts in docs/ARCHITECTURE.md, the transcript hash |
| Domain-based side check | your identity provider or meeting platform's signed-in attendee record | fail closed: unknown, look-alike and other domains are never the buyer |
| Exemplar proposer | Claude (already wired, optional), another LLM, a fine-tuned classifier | validators after, "inferred" class, named-human confirmation |
| Regex detectors | your own spoken-form detectors from a dev split | verbatim span, value re-derived from the span |
| Deals CSV | HubSpot or Salesforce read-only API or report | `account_domain`, `domain_aliases` |
| Mock CRM | a reviewed HubSpot or Salesforce write connector | idempotency keys, expectations, dead letter, bundle approval |
| JSONL audit chains | your SIEM or append-only store | hash-chain format; no utterance text in logs |

## Customise for your stack
- `config/transcripts.json`: your `seller_domains`, ASR and overlap thresholds, mapping confidence, which fields count as identity fields, transcript age limit, proposer settings. Bump `version` when you change a rule and re-run the evals.
- `config/policy.json` (vendored from slice 2): what Commit needs and age limits.
- `config/approvers.json`: your named reviewers and who may release held category changes.
- Add `domain_aliases` for parent and subsidiary domains so real buyers are not marked impostor.
- Build `config/exemplars_v2.jsonl` from your own dev calls; keep a separate locked held-out split.

## Vendored code
`dec/`, `dee/` and three config files are copied unchanged from commit-evidence-calibration-guard at commit `1a3bff0` (see `VENDORED.md`). `VENDORED.sha256` pins every file; tests and the failure suite fail if any changes.

## Production gaps
- Real recorder exports with a hash the rep cannot edit; today the hash is in a CSV I generated.
- Real join identity from the meeting platform. Domain matching alone cannot tell two people at the same company apart.
- Recall: 138/226 on my held-out pool; economic-buyer phrasing is the biggest gap. A labelled sample of real calls is the next step, not more hand-written rules.
- A live Claude run measured on that sample; today it is a scripted fake.
- A real clock in `agent.py` (it uses a fixed demo date).
- Multilingual calls, nicknames, shared mailboxes, guests forwarding invites, mergers.
- Call-recording consent, privacy review of storing quotes, DPIA where required, retention rules.
- A reviewed write connector, monitoring, alerting and an owner.
