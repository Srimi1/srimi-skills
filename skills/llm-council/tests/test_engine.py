import json
import threading
import unittest

from scripts.council_engine import TITLE_PROMPT_PREFIX, ProviderError, create_turn, parse_ballot, run_turn


MEMBERS = ["test/alpha", "test/beta"]
CHAIRMAN = "test/lead"
TITLE = "test/title"
REVIEW = "Response A explains the risks. Response B gives a more complete plan.\n\nFINAL RANKING:\n1. Response B\n2. Response A"


class BallotTests(unittest.TestCase):
    def test_accepts_a_complete_ballot_and_counts_only_the_final_block(self):
        parsed, error = parse_ballot(REVIEW.replace("\n", "\r\n"), ["Response A", "Response B"])
        self.assertEqual(parsed, ["Response B", "Response A"])
        self.assertIsNone(error)

    def test_rejects_incomplete_duplicate_unknown_and_unstructured_rankings(self):
        invalid = (
            "I prefer Response A and then Response B.",
            "FINAL RANKING:\n1. Response A",
            "FINAL RANKING:\n1. Response A\n2. Response A",
            "FINAL RANKING:\n1. Response C\n2. Response A",
            "FINAL RANKING:\n1. Response B\n3. Response A",
            "FINAL RANKING:\n1. Response B because it is accurate\n2. Response A",
            "FINAL RANKING:\n1. Response B\n2. Response A\nMy final remark.",
            "FINAL RANKING:\n1. Response B\n2. Response A\nFINAL RANKING:\n1. Response A",
        )
        for text in invalid:
            with self.subTest(text=text):
                self.assertIsNotNone(parse_ballot(text, ["Response A", "Response B"])[1])


class CouncilEngineTests(unittest.TestCase):
    def test_complete_parallel_turn_with_title_and_inspectable_evidence(self):
        turn = create_turn("Should we start with a pilot?", "Budget: 2 weeks", MEMBERS, CHAIRMAN, TITLE)
        answer_barrier = threading.Barrier(2, timeout=3)
        review_barrier = threading.Barrier(2, timeout=3)
        calls = []
        events = []

        def provider(model, messages):
            prompt = messages[0]["content"]
            calls.append((model, messages))
            if model == TITLE:
                return {"model": "actual/title", "text": '"Pilot Launch Decision"'}
            if model == CHAIRMAN:
                return {"model": "actual/lead", "text": "Run a limited pilot first."}
            if prompt.startswith("Evaluate the following"):
                review_barrier.wait()
                return {"model": model, "text": REVIEW}
            answer_barrier.wait()
            opinion = "Consider the costs." if model == MEMBERS[0] else "Consider the launch date."
            return {"model": "actual/" + model.split("/")[1], "text": f"Model: {model}\n{opinion}"}

        result = run_turn(turn, provider, lambda event: events.append((event, turn["status"])), title_requested=True, max_workers=3)
        self.assertIs(result, turn)
        self.assertEqual(turn["status"], "complete")
        self.assertEqual(turn["title"], "Pilot Launch Decision")
        self.assertEqual(turn["chairman"]["model"], "actual/lead")
        self.assertEqual(turn["label_to_model"], {"Response A": "actual/alpha", "Response B": "actual/beta"})
        self.assertEqual(turn["standings"], [
            {"label": "Response B", "model": "actual/beta", "average_rank": 1.0, "votes": 2},
            {"label": "Response A", "model": "actual/alpha", "average_rank": 2.0, "votes": 2},
        ])

        self.assertTrue(all(len(messages) == 1 and messages[0]["role"] == "user" for _, messages in calls))
        drafts = [messages[0]["content"] for model, messages in calls if messages[0]["content"].startswith("Question:")]
        self.assertEqual(drafts, ["Question:\nShould we start with a pilot?\n\nUser-selected context:\nBudget: 2 weeks"] * 2)
        reviews = [messages[0]["content"] for _, messages in calls if messages[0]["content"].startswith("Evaluate the following")]
        self.assertEqual(len(reviews), 2)
        self.assertEqual(reviews[0], reviews[1])
        for model in [*MEMBERS, "actual/alpha", "actual/beta"]:
            self.assertNotIn(model, reviews[0])
        self.assertIn("Response A:\nConsider the costs.", reviews[0])
        self.assertIn("Response B:\nConsider the launch date.", reviews[0])
        synthesis = next(messages[0]["content"] for model, messages in calls if model == CHAIRMAN)
        evidence = json.loads(synthesis.split("Council evidence:\n", 1)[1])
        self.assertEqual(evidence["label_to_model"], turn["label_to_model"])
        self.assertEqual(evidence["reviews"], turn["reviews"])
        self.assertEqual(evidence["standings"], turn["standings"])
        self.assertIn("Model: test/alpha", evidence["answers"][0]["text"])

        self.assertEqual([(event["type"], event.get("stage")) for event, _ in events], [
            ("stage_started", "answers"), ("stage_completed", "answers"),
            ("stage_started", "reviews"), ("stage_completed", "reviews"),
            ("stage_started", "chairman"), ("stage_completed", "chairman"),
            ("title_updated", None), ("turn_completed", None),
        ])
        self.assertEqual([status for _, status in events], ["running"] * 7 + ["complete"])

    def test_shared_title_model_runs_after_its_other_requests(self):
        shared = MEMBERS[0]
        turn = create_turn("Should we run a pilot?", "", MEMBERS, shared, shared)
        shared_calls = []

        def provider(model, messages):
            prompt = messages[0]["content"]
            if model == shared:
                shared_calls.append(prompt.splitlines()[0])
            if prompt.startswith("Evaluate the following"):
                return {"model": model, "text": REVIEW}
            if prompt.startswith(TITLE_PROMPT_PREFIX):
                return {"model": model, "text": "Pilot Decision"}
            return {"model": model, "text": "Start small."}

        run_turn(turn, provider, lambda event: None, title_requested=True)
        self.assertEqual(turn["status"], "complete")
        self.assertEqual(turn["title"], "Pilot Decision")
        self.assertEqual(len(shared_calls), 4)
        self.assertEqual(shared_calls[0], turn["question"])
        self.assertTrue(shared_calls[1].startswith("Evaluate the following"))
        self.assertTrue(shared_calls[2].startswith("You are the council chairman"))
        self.assertTrue(shared_calls[3].startswith(TITLE_PROMPT_PREFIX))

    def test_duplicate_returned_model_ids_keep_separate_ballots_and_standings(self):
        turn = create_turn("Which plan is feasible?", "", MEMBERS, CHAIRMAN)

        def provider(model, messages):
            prompt = messages[0]["content"]
            if prompt.startswith("Evaluate the following"):
                ballot = REVIEW if model == MEMBERS[0] else "FINAL RANKING:\n1. Response A\n2. Response B"
                return {"model": "actual/shared", "text": ballot}
            return {"model": "actual/shared", "text": "A draft or synthesis."}

        run_turn(turn, provider, lambda event: None)
        self.assertEqual([row["label"] for row in turn["standings"]], ["Response A", "Response B"])
        self.assertEqual([row["average_rank"] for row in turn["standings"]], [1.5, 1.5])
        self.assertEqual([row["votes"] for row in turn["standings"]], [2, 2])

    def test_no_usable_answers_preserves_failures_and_skips_later_stages(self):
        turn = create_turn("Does this work?", "", MEMBERS, CHAIRMAN)
        calls = []
        events = []

        def provider(model, messages):
            calls.append(model)
            if model == MEMBERS[0]:
                raise ProviderError("Provider timed out.")
            raise RuntimeError("sensitive-provider-detail")

        run_turn(turn, provider, events.append)
        self.assertCountEqual(calls, MEMBERS)
        self.assertEqual(turn["status"], "failed")
        self.assertEqual(turn["stages"]["reviews"]["status"], "skipped")
        self.assertEqual(turn["stages"]["chairman"]["status"], "skipped")
        self.assertEqual(events[1]["type"], "stage_error")
        self.assertEqual(len(turn["errors"]), 2)
        self.assertNotIn("sensitive-provider-detail", str(turn))

    def test_missing_answer_still_gets_review_and_chair_failure_is_inspectable(self):
        turn = create_turn("What should we do?", "", MEMBERS, CHAIRMAN)
        reviewers = []

        def provider(model, messages):
            prompt = messages[0]["content"]
            if model == CHAIRMAN:
                raise ProviderError("Chairman timed out.")
            if prompt.startswith("Evaluate the following"):
                reviewers.append(model)
                return {"model": model, "text": "Good reasoning.\nFINAL RANKING:\n1. Response A"}
            if model == MEMBERS[1]:
                return {"model": "actual/beta", "text": " "}
            return {"model": "actual/alpha", "text": "Try the smaller approach."}

        run_turn(turn, provider, lambda event: None)
        self.assertCountEqual(reviewers, MEMBERS)
        self.assertEqual(turn["status"], "partial")
        self.assertEqual(turn["standings"], [])
        self.assertIn("at least two", turn["standings_note"])
        self.assertEqual(len(turn["reviews"]), 2)
        self.assertTrue(all(review["valid"] for review in turn["reviews"]))
        self.assertIsNone(turn["chairman"])
        self.assertIn("actual/beta", [error["returned_model"] for error in turn["errors"]])
        self.assertIn("chairman", [error["stage"] for error in turn["errors"]])

    def test_invalid_reviews_remain_visible_and_failed_title_uses_local_fallback(self):
        turn = create_turn("Start with a focused rollout this month?", "", MEMBERS, CHAIRMAN, TITLE)
        events = []
        invalid_review = "Response B is my preference.\nFINAL RANKING:\n1. Response B\n2. Response B"

        def provider(model, messages):
            if model == TITLE:
                raise ProviderError("Title model unavailable.")
            text = invalid_review if messages[0]["content"].startswith("Evaluate the following") else "Use a focused rollout."
            return {"model": model, "text": text}

        run_turn(turn, provider, events.append, title_requested=True)
        self.assertEqual(turn["status"], "partial")
        self.assertEqual(turn["title"], "Start with a focused rollout")
        self.assertIn({"type": "title_updated", "turn_id": turn["id"], "title": turn["title"], "source": "local"}, events)
        self.assertEqual(turn["standings"], [])
        self.assertIn("No complete", turn["standings_note"])
        self.assertTrue(all(review["text"] == invalid_review and not review["valid"] for review in turn["reviews"]))
        self.assertEqual(turn["chairman"]["text"], "Use a focused rollout.")


if __name__ == "__main__":
    unittest.main()
