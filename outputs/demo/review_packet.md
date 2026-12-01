# Call-transcript evidence review packet

As of 2026-12-01. All data in this repo is synthetic. Nothing below has been written to a CRM.
Quotes are verbatim from recorder-verified transcripts. Quarantined lines are shown only as ids and hashes.

## D-9101 Fernbank Systems platform: rep called Commit, evidence supports Commit
- economic_buyer: satisfied = Hana Reid
- decision_process: satisfied = 2026-12-09
- paper_process: satisfied = in_progress
  - "Yeah um the the budget sits with me, I sign off on it." (Hana Reid, D-9101-C1 D-9101-C1-U02, explicit)
  - "the steering group decides on the 9th of December" (Hana Reid, D-9101-C1 D-9101-C1-U03, explicit)
  - "Our lawyers are going through the MSA now." (Hana Reid, D-9101-C1 D-9101-C1-U04, explicit)
  - "Hi Priya, our counsel is reading the draft agreement now." (Hana Reid, N-1 , explicit)

## D-9102 Marlowe Freight platform: rep called Commit, evidence supports Pipeline (held: category change needs a manager)
- economic_buyer: missing
- decision_process: missing
- paper_process: missing
- REVIEW call:D-9102-C1:drop: transcript_hash_mismatch_edited_after_export
- REVIEW utt:D-9102-C1-U01:transcript_hash_mismatch_edited_after_export: transcript_hash_mismatch_edited_after_export would have claimed economic_buyer=<speaker>
- REVIEW utt:D-9102-C1-U02:transcript_hash_mismatch_edited_after_export: transcript_hash_mismatch_edited_after_export would have claimed decision_process=2026-12-10
- REVIEW utt:D-9102-C1-U04:transcript_hash_mismatch_edited_after_export: transcript_hash_mismatch_edited_after_export would have claimed paper_process=complete

## D-9103 Oakhurst Dairy platform: rep called Best Case, evidence supports Best Case
- economic_buyer: missing
- decision_process: satisfied = 2026-12-15
- paper_process: satisfied = complete
  - "We decide on 15 Dec, the exec team signs off then." (Lena Quinn, D-9103-C1 D-9103-C1-U01, explicit)
  - "Legal have no further comments on the contract." (buyer side, D-9103-C1 D-9103-C1-U03, explicit)
- REVIEW utt:D-9103-C1-U02:identity_ambiguous: shared_device_identity_ambiguous would have claimed economic_buyer=<speaker>

## D-9104 Bluepeak Corp platform: rep called Commit, evidence supports Commit
- economic_buyer: satisfied = Raj Mensah
- decision_process: satisfied = 2026-12-11
- paper_process: satisfied = in_progress
  - "The committee meets on 11 Dec to choose." (Raj Mensah, D-9104-C1 D-9104-C1-U03, explicit)
  - "Security is reviewing your questionnaire this week." (Raj Mensah, D-9104-C1 D-9104-C1-U04, explicit)
  - "Honestly the money is mine to spend on this." (Raj Mensah, D-9104-C1 D-9104-C1-U02, inferred_confirmed)
- PROPOSAL c72787d76dfd [confirmed]: economic_buyer=Raj Mensah from "Honestly the money is mine to spend on this." (proposal:exemplar-knn-v1)

## D-9105 Halden Retail platform: rep called Commit, evidence supports Pipeline (held: category change needs a manager)
- economic_buyer: missing
- decision_process: missing
- paper_process: missing
- REVIEW utt:D-9105-C1-U02:unverified: manual_tag_by_rep would have claimed economic_buyer=<speaker>
- REVIEW utt:D-9105-C1-U03:external: third_party_domain would have claimed paper_process=complete
- REVIEW utt:D-9105-C1-U05:confirmation_only: buyer only agreed with the seller's leading question; ask the buyer to state it
- REVIEW utt:D-9105-C1-U06:quarantined: instruction_shaped
- REVIEW utt:D-9105-C1-U07:low_asr_confidence: low_asr_confidence would have claimed decision_process=2026-12-12

## D-9106 Corvid Health platform: rep called Best Case, evidence supports Best Case
- economic_buyer: rep_reported_only = unknown
- decision_process: missing
- paper_process: rep_reported_only = complete
- REVIEW call:D-9106-C1:downgrade: manual_upload_not_recorder
- REVIEW utt:D-9106-C1-U01:rep_reported: manual_upload_not_recorder would have claimed economic_buyer=<speaker>
- REVIEW utt:D-9106-C1-U02:rep_reported: manual_upload_not_recorder would have claimed paper_process=complete
- REVIEW utt:D-9106-C2-U02:unverified: speaker_not_mapped would have claimed paper_process=complete

## D-9107 Easton Mills platform: rep called Commit, evidence supports Best Case (held: category change needs a manager)
- economic_buyer: missing
- decision_process: satisfied = 2026-12-14
- paper_process: missing
  - "The steering group picks a vendor on the 14th of December." (Clara Haddad, D-9107-C1 D-9107-C1-U05, explicit)
- REVIEW utt:D-9107-C1-U01:impostor: lookalike_account_domain would have claimed economic_buyer=<speaker>
- REVIEW utt:D-9107-C1-U02:relayed_speech: relayed_speech would have claimed paper_process=complete
- REVIEW utt:D-9107-C1-U04:crosstalk: crosstalk would have claimed paper_process=complete
