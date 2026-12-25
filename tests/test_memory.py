import json
import os
import tempfile
import unittest

from memagent.agent import MemoryAgent
from memagent.extract import extract
from memagent.store import DAY, MemoryStore


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "m.db")
        self.clock = Clock()
        self.store = MemoryStore(self.path, clock=self.clock)

    def tearDown(self):
        self.store.close()

    def test_survives_restart(self):
        self.store.remember("user.name", "The user's name is Alex.", 0.9)
        self.store.close()
        self.store = MemoryStore(self.path, clock=self.clock)
        self.assertEqual(self.store.recall("what is my name")[0].text, "The user's name is Alex.")

    def test_same_key_supersedes_but_keeps_history(self):
        self.store.remember("user.cloud", "The team runs on AWS.")
        self.store.remember("user.cloud", "The team runs on GCP.")
        self.assertEqual([m.text for m in self.store.active()], ["The team runs on GCP."])
        self.assertEqual(self.store.history("user.cloud"), ["The team runs on AWS.", "The team runs on GCP."])

    def test_recency_decays_with_half_life(self):
        self.store.remember("a", "deploys happen on friday")
        self.clock.t += 14 * DAY
        self.assertAlmostEqual(self.store.recall("deploys friday")[0].recency, 0.5, places=3)

    def test_relevance_beats_unrelated_memory(self):
        self.store.remember("user.cloud", "The team runs on AWS.", 0.5)
        self.store.remember("user.allergy", "The user is allergic to peanuts.", 0.95)
        self.assertEqual(self.store.recall("which cloud do we run on")[0].key, "user.cloud")

    def test_min_relevance_filters_noise(self):
        self.store.remember("user.cloud", "The team runs on AWS.")
        self.assertEqual(self.store.recall("what is our on-call rota", min_relevance=0.15), [])

    def test_forget(self):
        self.store.remember("user.name", "Alex")
        self.assertEqual(self.store.forget("user.name"), 1)
        self.assertEqual(self.store.active(), [])


class ExtractTest(unittest.TestCase):
    def test_extracts_facts_with_original_case(self):
        facts = extract("Hi, my name is Alex and I'm a platform engineer at a startup.")
        self.assertIn(("user.name", "The user's name is Alex.", 0.9), facts)
        self.assertIn(("user.role", "The user is a platform engineer.", 0.7), facts)

    def test_change_of_cloud_uses_same_key(self):
        self.assertEqual(extract("We run on AWS.")[0][0], extract("We migrated to GCP last month.")[0][0])

    def test_small_talk_saves_nothing(self):
        self.assertEqual(extract("thanks, that helped!"), [])


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore(os.path.join(tempfile.mkdtemp(), "m.db"))
        self.agent = MemoryAgent(self.store)

    def test_remembers_then_answers(self):
        self.agent.chat("We run on AWS with EKS.")
        reply, saved, recalled = self.agent.chat("Which cloud do we run on?")
        self.assertIn("AWS", reply)
        self.assertEqual(saved, [])

    def test_admits_when_it_does_not_know(self):
        self.assertIn("don't have anything", self.agent.chat("What is our on-call rota?")[0])

    def test_live_mode_saves_through_tool(self):
        try:
            import anthropic
        except ImportError:
            self.skipTest("anthropic not installed")
        try:
            import httpx2 as httpx     # anthropic 1.0 and later
        except ImportError:
            import httpx               # anthropic 0.x, the last to support Python 3.9
        replies = [
            {"stop_reason": "tool_use", "content": [{"type": "tool_use", "id": "t1", "name": "save_memory",
                                                      "input": {"key": "user.cloud", "text": "Runs on GCP.", "importance": 0.8}}]},
            {"stop_reason": "end_turn", "content": [{"type": "text", "text": "Noted: you're on GCP."}]},
        ]
        sent = []

        def handler(req):
            sent.append(json.loads(req.content))
            r = replies[len(sent) - 1]
            return httpx.Response(200, json={"id": "m", "type": "message", "role": "assistant",
                                             "model": "claude-opus-5-5", "stop_sequence": None,
                                             "usage": {"input_tokens": 1, "output_tokens": 1}, **r})

        client = anthropic.Anthropic(api_key="t", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        agent = MemoryAgent(self.store, live=True, client=client)
        reply, saved, _ = agent.chat("We moved to GCP.")
        self.assertEqual(reply, "Noted: you're on GCP.")
        self.assertEqual(saved, [("user.cloud", "Runs on GCP.")])
        self.assertEqual(self.store.active()[0].text, "Runs on GCP.")
        self.assertEqual(sent[1]["messages"][-1]["content"][0]["tool_use_id"], "t1")


if __name__ == "__main__":
    unittest.main()
