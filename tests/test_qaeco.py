import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from qaeco import agents, llm, orchestrator as o

REQ = o.load("requirements.json")[1]


def fake_client(payload, stop_reason="end_turn"):
    reply = SimpleNamespace(model=llm.MODEL, stop_reason=stop_reason,
                            usage=SimpleNamespace(input_tokens=1000, output_tokens=100),
                            content=[SimpleNamespace(type="text", text=json.dumps(payload))])
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply)))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def test_vague_requirement_is_questioned_not_tested(self):
        found = agents.requirement_agent(o.load("requirements.json")[3])
        self.assertFalse(found["testable"])
        self.assertTrue(found["questions"])

    def test_validation_rejects_wrong_expectation(self):
        bad = {"requirement": REQ["id"], "value": 1000, "expected": "rejected", "kind": "boundary"}
        passed, rejected = agents.validation_agent(REQ, [bad])
        self.assertEqual((passed, rejected[0]["reason"]), ([], "expected result contradicts the requirement"))

    def test_nothing_runs_without_approval(self):
        o.design(self.out)
        with self.assertRaises(ValueError):
            o.execute(self.out)
        self.assertFalse((self.out / "generated_tests.py").exists())

    def test_finds_both_planted_defects_and_logs_the_reviewer(self):
        o.design(self.out)
        o.approve(self.out, "qa-lead")
        result = o.execute(self.out)
        self.assertEqual({d["function"] for d in result["defects"]}, {"provision_bandwidth", "login_status"})
        self.assertEqual(result["summary"]["failed"], 2)
        self.assertEqual(result["summary"]["gaps"], ["REQ-104"])
        self.assertIn("qa-lead", (self.out / "audit.jsonl").read_text(encoding="utf-8"))

    def test_llm_cases_are_validated_and_costed(self):
        usage = []
        payload = {"cases": [{"value": 10, "expected": "accepted", "kind": "boundary"},
                             {"value": 5, "expected": "accepted", "kind": "typical"}]}
        passed, rejected = agents.validation_agent(REQ, llm.design_cases(REQ, usage, fake_client(payload)))
        self.assertEqual((len(passed), len(rejected)), (1, 1))
        self.assertGreater(usage[0]["usd"], 0)

    def test_incomplete_reply_is_not_used(self):
        with self.assertRaises(RuntimeError):
            llm.design_cases(REQ, [], fake_client({"cases": []}, "max_tokens"))


if __name__ == "__main__":
    unittest.main()
