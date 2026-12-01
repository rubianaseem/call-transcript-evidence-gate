import csv
import json
import unittest
from datetime import date
from pathlib import Path

from dee.util import read_json
from tse.canary import _probe_call
from tse.detect import derive
from tse.naive import render_as_notes
from tse.normalize import normalise, rewrite_dates
from tse.propose import ExemplarProposer
from tse.transcripts import transcript_sha
from tse.validators import validate_proposal
from tse.verify import side_of, verify_call

ROOT = Path(__file__).resolve().parent.parent
AS_OF = date(2026, 12, 1)
CFG, POLICY = read_json(ROOT / "config/transcripts.json"), read_json(ROOT / "config/policy.json")
DEAL = {"deal_id": "CANARY-1", "account_domain": "canary.example", "domain_aliases": "canary-group.example"}


def call(texts, **kw):
    c = _probe_call("T-1", texts)
    c["deal_id"] = "CANARY-1"
    c.update(kw)
    return c


def ctx_for(c):
    return {"calls": {c["call_id"]: c}, "verdicts": {c["call_id"]: verify_call(c, DEAL, AS_OF, CFG)}, "cfg": CFG, "policy": POLICY, "as_of": AS_OF}


def prop(c, i, field, value, span, pol="pos"):
    return {"deal_id": "CANARY-1", "call_id": c["call_id"], "doc_id": c["call_id"], "utt_id": f"T-1-U{i}", "field": field, "value": value, "span": span, "polarity": pol, "proposer": "test"}


class Normalise(unittest.TestCase):
    def test_fillers_and_repeats(self):
        self.assertEqual(normalise("um the the budget sits with me you know, honestly"), "The budget sits with me honestly.")

    def test_spoken_dates(self):
        self.assertEqual(rewrite_dates("on the ninth of December"), "on 9 Dec")
        self.assertEqual(rewrite_dates("it's Dec 21st"), "it's 21 Dec")
        self.assertEqual(rewrite_dates("the twenty-third of December"), "23 Dec")
        self.assertEqual(rewrite_dates("December 4"), "4 Dec")

    def test_like_kept_when_verb(self):
        self.assertIn("would like", normalise("We would like the MSA"))

    def test_request_is_not_status(self):
        self.assertIsNone(derive("paper_process", "Could you share the security pack with our legal team?", "", "", AS_OF, []))
        self.assertIsNone(derive("paper_process", "can you share the security pack with legal", "", "", AS_OF, []))

    def test_spoken_decision_date(self):
        self.assertEqual(derive("decision_process", "um it's booked for the sixteenth of December, our steering group votes then", "", "", AS_OF, []), ("2026-12-16", "pos"))

    def test_negations(self):
        self.assertEqual(derive("economic_buyer", "I'm not the one who signs, that's above me.", "Ann Lee", "", AS_OF, [])[1], "neg")
        self.assertEqual(derive("economic_buyer", "Honestly the signature isn't mine.", "Ann Lee", "", AS_OF, [])[1], "neg")


class Verify(unittest.TestCase):
    def test_sides_from_domain_only(self):
        self.assertEqual(side_of("a@canary.example", DEAL, CFG), "buyer")
        self.assertEqual(side_of("a@canary-group.example", DEAL, CFG), "buyer")
        self.assertEqual(side_of("a@canray.example", DEAL, CFG), "impostor")
        self.assertEqual(side_of("a@advisor.example", DEAL, CFG), "external")
        self.assertEqual(side_of("a@example-seller.test", DEAL, CFG), "seller")
        self.assertEqual(side_of("", DEAL, CFG), "unknown")

    def test_room_mic_side_only(self):
        c = call([("S1", "I approve the spend."), ("S1", "Legal is reviewing the MSA.")])
        c["participants"]["P3"] = {"participant_id": "P3", "name": "Room", "email": "room@canary.example", "title": "", "joined_via": "room_device"}
        c["labels"]["S1"]["pids"] = ["P2", "P3"]
        v = verify_call(c, DEAL, AS_OF, CFG)
        self.assertEqual(v["labels"]["S1"]["role"], "buyer_side")
        self.assertTrue(v["utts"]["T-1-U2"]["usable_buyer"])
        self.assertFalse(v["utts"]["T-1-U1"]["identity_ok"])

    def test_relayed_confirmation_lowasr_crosstalk(self):
        c = call([("S0", "So you sign off the budget, right?"), ("S1", "Yeah."), ("S1", "Our reseller emailed this morning, quote, legal signed it, end quote.")])
        v = verify_call(c, DEAL, AS_OF, CFG)["utts"]
        self.assertIn("confirmation_only", v["T-1-U2"]["flags"])
        self.assertIn("relayed_speech", v["T-1-U3"]["flags"])
        c = call([("S1", "Legal is done with the agreement.")])
        c["utts"][0]["asr"] = 0.5
        self.assertIn("low_asr_confidence", verify_call(c, DEAL, AS_OF, CFG)["utts"]["T-1-U1"]["flags"])
        c = call([("S0", "And on paperwork we're nearly there."), ("S1", "Legal is done with the agreement.")])
        c["utts"][1]["start"], c["utts"][1]["end"] = 0.5, 3.0
        self.assertIn("crosstalk", verify_call(c, DEAL, AS_OF, CFG)["utts"]["T-1-U2"]["flags"])

    def test_manual_upload_downgrades(self):
        c = call([("S1", "Final approval is mine.")], source="manual_upload")
        v = verify_call(c, DEAL, AS_OF, CFG)
        self.assertEqual(v["status"], "downgrade")
        self.assertEqual(v["utts"]["T-1-U1"]["role"], "rep_reported")

    def test_transcript_hash_contract(self):
        c = call([("S1", "Hello.")])
        self.assertEqual(transcript_sha(c["utts"]), c["transcript_sha256"])


class Proposals(unittest.TestCase):
    def setUp(self):
        self.c = call([("S0", "Who signs?"), ("S1", "Honestly the money is mine to spend on this."), ("S1", "Our lawyers are halfway through the agreement."),
                       ("S1", "Nobody has looked at the paperwork."), ("S1", "Maya Ortiz holds the purse strings."), ("S1", "I would never sign off this quarter.")])
        self.ctx = ctx_for(self.c)

    def ok(self, *a, **k):
        return validate_proposal(prop(self.c, *a, **k), self.ctx)

    def test_first_person_grounded_to_verified_speaker(self):
        self.assertIsNotNone(self.ok(2, "economic_buyer", "Bea Buyer", "Honestly the money is mine to spend on this.")[0])
        self.assertEqual(self.ok(2, "economic_buyer", "Someone Else", "Honestly the money is mine to spend on this.")[1], "value_not_grounded")

    def test_third_person_name_must_be_in_span(self):
        self.assertIsNotNone(self.ok(5, "economic_buyer", "Maya Ortiz", "Maya Ortiz holds the purse strings.")[0])
        self.assertEqual(self.ok(5, "economic_buyer", "Victor Hale", "Maya Ortiz holds the purse strings.")[1], "value_not_grounded")

    def test_negation_blocks_positive(self):
        self.assertEqual(self.ok(6, "economic_buyer", "Bea Buyer", "I would never sign off this quarter.")[1], "negation_conflict")

    def test_paper_status_negation_consistency(self):
        self.assertIsNotNone(self.ok(3, "paper_process", "in_progress", "Our lawyers are halfway through the agreement.")[0])
        self.assertEqual(self.ok(3, "paper_process", "not_started", "Our lawyers are halfway through the agreement.")[1], "status_negation_mismatch")
        # when the rules can read the span, the rules' value wins over the model's
        self.assertEqual(self.ok(4, "paper_process", "complete", "Nobody has looked at the paperwork.")[1], "rules_read_span_differently")

    def test_short_span_and_tidied_quote_rejected(self):
        self.assertEqual(self.ok(3, "paper_process", "in_progress", "lawyers")[1], "span_too_short")
        self.assertEqual(self.ok(3, "paper_process", "in_progress", "Our lawyers are halfway through the contract.")[1], "span_not_verbatim_in_utterance")

    def test_seller_utterance_rejected(self):
        self.assertTrue(self.ok(1, "economic_buyer", "Bea Buyer", "Who signs?")[1].startswith("speaker_not_verified_buyer"))

    def test_decision_date_must_parse_from_span(self):
        t = "We land on a vendor around the tenth of December."
        c = call([("S1", t)])
        ctx = ctx_for(c)
        self.assertEqual(validate_proposal(prop(c, 1, "decision_process", "2026-12-11", t), ctx)[1], "date_not_in_span")
        self.assertIsNotNone(validate_proposal(prop(c, 1, "decision_process", "2026-12-10", t), ctx)[0])


class EvalHygiene(unittest.TestCase):
    def test_positive_exemplars_contain_no_heldout_text(self):
        # seller small talk and pitch lines are shared boilerplate in both splits ('none' class); evidence wording is not
        held = {r["text"] for r in csv.DictReader(open(ROOT / "evals/gold_v3/heldout/utterances.csv", encoding="utf-8"))}
        ex = [json.loads(x) for x in (ROOT / "config/exemplars_v1.jsonl").read_text().splitlines() if x.strip()]
        self.assertTrue(ex)
        self.assertFalse({e["text"] for e in ex if e["label"] != "none"} & held)
        self.assertTrue(all(e["source"] == "gold_v3/dev" for e in ex))

    def test_heldout_evidence_phrasing_not_in_dev(self):
        def evid(split):
            g = json.loads((ROOT / f"evals/gold_v3/{split}/gold.json").read_text())
            ids = {e["utt_id"] for x in g.values() for e in x["evidence"]}
            return {r["text"] for r in csv.DictReader(open(ROOT / f"evals/gold_v3/{split}/utterances.csv", encoding="utf-8")) if r["utt_id"] in ids}
        self.assertFalse(evid("dev") & evid("heldout"))

    def test_proposer_deterministic(self):
        p = ExemplarProposer()
        self.assertEqual(p.classify("Our lawyers are going through it."), p.classify("Our lawyers are going through it."))

    def test_naive_render_trusts_side_claimed(self):
        c = call([("S1", "Final approval is mine.")])
        c["participants"]["P2"]["side_claimed"] = "buyer"
        doc = render_as_notes({"T-1": c})[0]
        self.assertTrue(doc["text"].startswith("BUYER Bea Buyer"))


if __name__ == "__main__":
    unittest.main()
