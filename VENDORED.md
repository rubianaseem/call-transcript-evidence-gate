# Vendored slices 1 and 2

`dee/` and `dec/` and three config files (`config/policy.json`, `config/provenance.json`, `config/calibration.json`) are copied unchanged from my
slice 2 repo [commit-evidence-calibration-guard](https://github.com/rubianaseem/commit-evidence-calibration-guard) at commit
`1a3bff0f606c40714c55f617433655427bee1d8e` (MIT, same author). `dee/` is itself slice 1, [deal-evidence-engine](https://github.com/rubianaseem/deal-evidence-engine),
with the small patches slice 2 documented in its own repo.

They are vendored, not re-published. Slice 3 (`tse/`) calls slice 2's guard and paraphrase detectors for emails and notes, slice 1's
evidence validator rules, category rules (`dee.assess`), update-plan builder, executor and mock CRM, and adds speaker verification for
recorded call transcripts, a model-assisted proposal lane, a canary self-test and its own hash-bound approval around them.
`VENDORED.sha256` pins every vendored file; the unit tests and the failure suite fail if any of them changes. Fixes to slices 1 and 2
belong upstream.
