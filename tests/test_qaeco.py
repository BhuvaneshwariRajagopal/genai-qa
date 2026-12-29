import io
import json
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path
from types import SimpleNamespace

from qaeco import agents, apptests, jira, llm, orchestrator as o, scenarios, stories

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


class JiraTests(unittest.TestCase):
    ENV = {"JIRA_BASE_URL": "https://example.atlassian.net", "JIRA_EMAIL": "qa@example.com", "JIRA_API_TOKEN": "not-a-real-token"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.sample = jira.load_file(o.ROOT / "data" / "jira_sample.json")

    def opener(self, *pages):
        replies, urls = list(pages), []

        def open_(request, timeout):
            urls.append(request.full_url)
            return io.BytesIO(json.dumps(replies.pop(0)).encode())
        return SimpleNamespace(open=open_), urls

    def test_search_follows_page_tokens(self):
        fake, urls = self.opener({"issues": self.sample[:2], "nextPageToken": "t1"}, {"issues": self.sample[2:], "isLast": True})
        with mock.patch.dict(os.environ, self.ENV):
            self.assertEqual(len(jira.search("project = QA", fake)), 4)
        self.assertIn("/rest/api/3/search/jql?", urls[0])
        self.assertIn("nextPageToken=t1", urls[1])

    def test_env_file_fills_only_unset_jira_variables(self):
        path = self.out / ".env"
        path.write_text('JIRA_EMAIL=file@example.com\nJIRA_API_TOKEN="abc=="\nPATH=nope\n', encoding="utf-8-sig")
        with mock.patch.dict(os.environ, {"JIRA_EMAIL": "shell@example.com"}, clear=True):
            jira.load_env(path)
            self.assertEqual(dict(os.environ), {"JIRA_EMAIL": "shell@example.com", "JIRA_API_TOKEN": "abc=="})

    def test_missing_or_insecure_settings_are_refused(self):
        for env in ({}, {**self.ENV, "JIRA_BASE_URL": "http://example.atlassian.net"}):
            with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(ValueError):
                jira.search("project = QA")

    def test_stories_run_through_the_pipeline(self):
        o.design(self.out, reqs=jira.requirements(self.sample), source="Jira export")
        o.approve(self.out, "qa-lead")
        result = o.execute(self.out)
        self.assertEqual(result["summary"]["failed"], 2)
        self.assertEqual(result["summary"]["gaps"], ["QA-104"])

    def test_bad_stories_become_questions(self):
        for lines in (["Function: __class__", "Input: x", "Rule: 1 to 2 => ok"],
                      ["Function: login_status", "Input: x", "Rule: 1 to 5 => active", "Rule: 5 to 9 => locked"],
                      ["Function: login_status", "Input: x", "Rule: lots => locked"]):
            content = [{"type": "paragraph", "content": [{"type": "text", "text": t}]} for t in lines]
            req = jira.to_requirement({"key": "QA-9", "fields": {"summary": "s", "description": {"type": "doc", "content": content}}})
            found = agents.requirement_agent(req)
            self.assertFalse(found["testable"], lines)
            self.assertTrue(found["questions"])


class ScenarioTests(unittest.TestCase):
    REQ = {"id": "QA-1", "title": "Login", "description": "Acceptance criteria\nThe account locks after 5 failed attempts."}

    def case(self, **changes):
        return {"criterion": "The account locks after 5 failed attempts.", "title": "Lockout", "category": "functional",
                "kind": "boundary", "preconditions": "A registered user", "steps": ["Enter a wrong password 5 times"],
                "expected": "=The account is locked", **changes}

    def test_only_cases_that_quote_the_story_are_kept(self):
        reply = {"cases": [self.case(), self.case(criterion="Users can reset by SMS")], "questions": ["How long?"]}
        result = scenarios.design([self.REQ], fake_client(reply))
        self.assertEqual([c["id"] for c in result["cases"]], ["TS-QA-1-01"])
        self.assertEqual(len(result["rejected"]), 1)
        self.assertEqual(result["questions"][0]["question"], "How long?")
        with tempfile.TemporaryDirectory() as tmp:
            text = scenarios.write(Path(tmp), result).read_text(encoding="utf-8-sig")
        self.assertIn("'=The account is locked", text)

    def test_cut_off_reply_skips_that_story_only(self):
        result = scenarios.design([self.REQ], fake_client({}, "max_tokens"))
        self.assertEqual(result["cases"], [])
        self.assertIn("max_tokens", result["questions"][0]["question"])


class StoryTests(unittest.TestCase):
    def test_nothing_is_written_until_create_and_never_twice(self):
        calls = []

        def jira_request(method, path, body=None):
            calls.append((method, path.split("?")[0], body))
            return {"fields": {"summary": "Raise a request"}} if method == "GET" else {"key": "KAN-99"}
        reply = {"summary": "Attach a file", "story": "As a customer...", "acceptance_criteria": ["A file can be attached."], "questions": []}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(jira, "request", jira_request):
            out = Path(tmp)
            stories.draft("attachments", "dev", "KAN-3", out, fake_client(reply))
            self.assertEqual([c[0] for c in calls], ["GET"])
            self.assertEqual(stories.create(out)["created"], "KAN-99")
            self.assertEqual(calls[1][2]["fields"]["summary"], "Develop: Attach a file")
            self.assertEqual(calls[2][1], "/rest/api/3/issueLink")
            with self.assertRaises(ValueError):
                stories.create(out)


class AppTests(unittest.TestCase):
    def test_both_planted_defects_are_found(self):
        def step(action, status, **more):
            return {"action": action, "email": "customer@example.com", "password": "wrong", "type": "", "description": "",
                    "signed_in": True, "repeat": 1, "expect_status": status, **more}
        cases = [{"id": i, "requirement": "KAN-1", "title": i, "criterion": "c", "preconditions": "", "steps": [], "expected": ""}
                 for i in ("lock", "incident", "query")]
        reply = {"tests": [
            {"scenario_id": "lock", "steps": [step("login", 401, repeat=5), step("login", 423, password="Demo-Pass-1")]},
            {"scenario_id": "incident", "steps": [step("submit_request", 400, type="incident")]},
            {"scenario_id": "query", "steps": [step("submit_request", 400, type="query")]},
            {"scenario_id": "made-up", "steps": [step("login", 200)]}], "skipped": []}
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "scenarios.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
            self.assertEqual(len(apptests.design(out, client=fake_client(reply))["tests"]), 3)
            failures = {r["scenario_id"] for r in apptests.run(out)["results"] if r["failure"]}
        self.assertEqual(failures, {"lock", "incident"})


if __name__ == "__main__":
    unittest.main()
