import json
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from policy_engine import (
    TITLE_PROMPT_PREFIX,
    create_turn,
    evaluate_applicability,
    parse_customer_audit,
    parse_judge_review,
    run_turn,
)

JUDGES = ["test/regulatory", "test/commercial"]
CUSTOMER = "test/customer"
CHAIR = "test/chair"
TITLE = "test/title"

VALID_REVIEW = (
    "Proposal A covers statutory consent. Proposal B protects credit refunds.\n\n"
    "SCORES:\n"
    "Proposal A: legal=9, accuracy=8, growth=7, clarity=8, comfort=8\n"
    "Proposal B: legal=8, accuracy=9, growth=8, clarity=9, comfort=9\n\n"
    "BOARDROOM RANKING:\n"
    "1. Proposal B\n"
    "2. Proposal A"
)

VALID_CUSTOMER = (
    "Proposal B reads like a real human wrote it and protects my credits.\n\n"
    "CUSTOMER AUDIT:\n"
    "COMFORT SCORE: 8\n"
    "PREFERRED PROPOSAL: Proposal B\n"
    "DEALBREAKERS:\n"
    "- None\n"
    "CUSTOMER VERDICT: APPLICABLE"
)


class ParserAndGateTests(unittest.TestCase):
    def test_parses_valid_judge_rubric_and_ranking(self):
        scores, ballot, error = parse_judge_review(VALID_REVIEW.replace("\n", "\r\n"), ["Proposal A", "Proposal B"])
        self.assertIsNone(error)
        self.assertEqual(ballot, ["Proposal B", "Proposal A"])
        self.assertEqual(scores["Proposal B"]["comfort"], 9)
        self.assertEqual(scores["Proposal A"]["legal"], 9)

    def test_rejects_malformed_judge_reviews(self):
        bad = (
            "No structured blocks at all.",
            "SCORES:\nProposal A: legal=9, accuracy=8, growth=7, clarity=8, comfort=8\nBOARDROOM RANKING:\n1. Proposal B\n2. Proposal A",
            "SCORES:\nProposal A: legal=11, accuracy=8, growth=7, clarity=8, comfort=8\nProposal B: legal=8, accuracy=8, growth=8, clarity=8, comfort=8\nBOARDROOM RANKING:\n1. Proposal B\n2. Proposal A",
            "SCORES:\nProposal A: legal=8, accuracy=8, growth=8, clarity=8, comfort=8\nProposal B: legal=8, accuracy=8, growth=8, clarity=8, comfort=8\nBOARDROOM RANKING:\n1. Proposal B\n2. Proposal B",
            "SCORES:\nProposal A: legal=8, accuracy=8, growth=8, clarity=8, comfort=8\nProposal B: legal=8, accuracy=8, growth=8, clarity=8, comfort=8\nBOARDROOM RANKING:\n1. Proposal B\n2. Proposal A\nExtra trailing text.",
        )
        for text in bad:
            with self.subTest(text=text):
                self.assertIsNotNone(parse_judge_review(text, ["Proposal A", "Proposal B"])[2])

    def test_parses_customer_audit_variants(self):
        parsed, error = parse_customer_audit(VALID_CUSTOMER, ["Proposal A", "Proposal B"])
        self.assertIsNone(error)
        self.assertEqual(parsed["comfort_score"], 8)
        self.assertEqual(parsed["preferred_proposal"], "Proposal B")
        self.assertEqual(parsed["dealbreakers"], [])
        self.assertEqual(parsed["verdict"], "APPLICABLE")

        veto_text = (
            "CUSTOMER AUDIT:\nCOMFORT SCORE: 4/10\nPREFERRED PROPOSAL: None\n"
            "DEALBREAKERS:\n- Hidden forfeiture clause\n- Unclear AI vendor sharing\n"
            "CUSTOMER VERDICT: NOT_APPLICABLE"
        )
        veto, err = parse_customer_audit(veto_text, ["Proposal A", "Proposal B"])
        self.assertIsNone(err)
        self.assertEqual(len(veto["dealbreakers"]), 2)
        self.assertIsNone(veto["preferred_proposal"])

    def test_rejects_malformed_customer_audit(self):
        bad = (
            "Looks okay to me.",
            "CUSTOMER AUDIT:\nCOMFORT SCORE: 15\nPREFERRED PROPOSAL: None\nDEALBREAKERS:\n- None\nCUSTOMER VERDICT: APPLICABLE",
            "CUSTOMER AUDIT:\nCOMFORT SCORE: 8\nPREFERRED PROPOSAL: Proposal Z\nDEALBREAKERS:\n- None\nCUSTOMER VERDICT: APPLICABLE",
            "CUSTOMER AUDIT:\nCOMFORT SCORE: 8\nPREFERRED PROPOSAL: None\nDEALBREAKERS:\nMissing bullet\nCUSTOMER VERDICT: APPLICABLE",
        )
        for text in bad:
            with self.subTest(text=text):
                self.assertIsNotNone(parse_customer_audit(text, ["Proposal A", "Proposal B"])[1])

    def test_applicability_gate_blocks_vetoes_low_comfort_and_dealbreakers(self):
        self.assertFalse(evaluate_applicability(None, 7)["passed"])
        self.assertEqual(evaluate_applicability(None, 7)["status"], "not_applicable")

        passed = evaluate_applicability(
            {"valid": True, "comfort_score": 8, "verdict": "APPLICABLE", "preferred_proposal": "Proposal B", "dealbreakers": []},
            7,
        )
        self.assertTrue(passed["passed"])
        self.assertEqual(passed["status"], "applicable")

        low = evaluate_applicability(
            {"valid": True, "comfort_score": 6, "verdict": "APPLICABLE", "preferred_proposal": "Proposal A", "dealbreakers": []},
            7,
        )
        self.assertFalse(low["passed"])
        self.assertEqual(low["status"], "not_applicable")

        vetoed = evaluate_applicability(
            {"valid": True, "comfort_score": 9, "verdict": "NOT_APPLICABLE", "preferred_proposal": None, "dealbreakers": ["Unfair term"]},
            7,
        )
        self.assertFalse(vetoed["passed"])
        self.assertEqual(vetoed["status"], "not_applicable")

        amend = evaluate_applicability(
            {"valid": True, "comfort_score": 8, "verdict": "APPLICABLE", "preferred_proposal": "Proposal B", "dealbreakers": ["Explain expiry"]},
            7,
        )
        self.assertFalse(amend["passed"])
        self.assertEqual(amend["status"], "amend_required")


class PolicyEngineRunTests(unittest.TestCase):
    def test_complete_boardroom_turn_strips_signatures_and_enforces_customer_gate(self):
        turn = create_turn("Draft refund policy", "Zero-credit loss on failure", JUDGES, CUSTOMER, CHAIR, TITLE, 7)
        proposal_barrier = threading.Barrier(2, timeout=3)
        calls = []
        events = []

        def provider(model, messages):
            prompt = messages[0]["content"]
            calls.append((model, prompt))
            if model == TITLE:
                return {"model": "actual/title", "text": '"Refund Policy Review"'}
            if model == CHAIR:
                return {"model": "actual/chair", "text": "Approved final policy."}
            if model == CUSTOMER:
                return {"model": "actual/customer", "text": VALID_CUSTOMER}
            if prompt.startswith("Evaluate the following anonymized"):
                return {"model": "actual/" + model.split("/")[1], "text": VALID_REVIEW}
            proposal_barrier.wait()
            role = turn["judge_angles"][model]["label"]
            return {"model": "actual/" + model.split("/")[1], "text": f"Role: {role}\nModel: {model}\nKeep refunds fair."}

        result = run_turn(turn, provider, lambda event: events.append(event), title_requested=True, max_workers=4)
        self.assertIs(result, turn)
        self.assertEqual(turn["status"], "complete")
        self.assertEqual(turn["title"], "Refund Policy Review")
        self.assertTrue(turn["applicability"]["passed"])
        self.assertEqual(turn["standings"][0]["label"], "Proposal B")
        self.assertEqual(turn["standings"][0]["average_score"], 8.6)

        review_prompt = next(p for _, p in calls if p.startswith("Evaluate the following anonymized"))
        customer_prompt = next(p for m, p in calls if m == CUSTOMER)
        for text in (review_prompt, customer_prompt):
            self.assertNotIn("test/regulatory", text)
            self.assertNotIn("Regulatory & Privacy Judge", text)
            self.assertIn("Proposal A:\nKeep refunds fair.", text)

        chair_prompt = next(p for m, p in calls if m == CHAIR)
        self.assertIn("PASSED the Applicability Gate", chair_prompt)
        evidence = json.loads(chair_prompt.split("Boardroom evidence:\n", 1)[1])
        self.assertEqual(evidence["applicability"]["status"], "applicable")

    def test_vetoed_turn_instructs_chair_not_to_publish_unconditionally(self):
        turn = create_turn("Strict no-refund policy", "All fees final", JUDGES, CUSTOMER, CHAIR)
        chair_prompts = []

        def provider(model, messages):
            prompt = messages[0]["content"]
            if model == CHAIR:
                chair_prompts.append(prompt)
                return {"model": CHAIR, "text": "BLOCKED — NOT APPLICABLE"}
            if model == CUSTOMER:
                return {
                    "model": CUSTOMER,
                    "text": "Unfair forfeiture.\n\nCUSTOMER AUDIT:\nCOMFORT SCORE: 3\nPREFERRED PROPOSAL: None\nDEALBREAKERS:\n- Zero refunds even on app crashes\nCUSTOMER VERDICT: NOT_APPLICABLE",
                }
            if prompt.startswith("Evaluate the following anonymized"):
                return {"model": model, "text": VALID_REVIEW}
            return {"model": model, "text": "Keep strict no-refund clause."}

        run_turn(turn, provider, lambda event: None)
        self.assertFalse(turn["applicability"]["passed"])
        self.assertEqual(turn["applicability"]["status"], "not_applicable")
        self.assertIn("DID NOT PASS the Applicability Gate", chair_prompts[0])

    def test_shared_title_model_runs_after_main_stages(self):
        order = []
        turn = create_turn("Draft terms", "", JUDGES, CUSTOMER, CHAIR, title_model=CHAIR)

        def provider(model, messages):
            prompt = messages[0]["content"]
            if prompt.startswith(TITLE_PROMPT_PREFIX):
                order.append("title")
                return {"model": model, "text": "Terms Boardroom"}
            if model == CHAIR:
                order.append("chair")
                return {"model": model, "text": "Final terms."}
            if model == CUSTOMER:
                return {"model": model, "text": VALID_CUSTOMER}
            if prompt.startswith("Evaluate the following anonymized"):
                return {"model": model, "text": VALID_REVIEW}
            return {"model": model, "text": "Draft proposal."}

        run_turn(turn, provider, lambda event: None, title_requested=True)
        self.assertEqual(order, ["chair", "title"])
        self.assertEqual(turn["title"], "Terms Boardroom")

    def test_no_usable_proposals_skips_downstream_stages(self):
        turn = create_turn("Draft policy", "", JUDGES, CUSTOMER, CHAIR)

        def provider(model, messages):
            return {"model": model, "text": ""}

        run_turn(turn, provider, lambda event: None)
        self.assertEqual(turn["status"], "failed")
        self.assertFalse(turn["applicability"]["passed"])
        self.assertEqual(turn["stages"]["reviews"]["status"], "skipped")
        self.assertEqual(turn["stages"]["customer"]["status"], "skipped")
        self.assertEqual(turn["stages"]["chair"]["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
