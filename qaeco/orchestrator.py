"""Plain code owns sequencing, approval gates and the audit trail. No model decides what runs next."""
from __future__ import annotations
import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

from . import agents, llm, report

ROOT = Path(__file__).resolve().parent.parent


def load(name: str):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def audit(out: Path, event: str, **details) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "audit.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **details}) + "\n")


def save(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2), encoding="utf-8")


def design(out: Path, use_llm: bool = False, client=None, reqs: list | None = None, source: str = "sample data") -> dict:
    """Requirement -> Test Design -> Validation. Ends at the first human gate."""
    cases, rejected, analysis, usage = [], [], [], []
    reqs = load("requirements.json") if reqs is None else reqs
    for req in reqs:
        found = agents.requirement_agent(req)
        analysis.append(found)
        if not found["testable"]:
            continue
        drafted = None
        if use_llm:
            try:
                drafted = llm.design_cases(req, usage, client)
            except Exception as ex:  # fall back to the rules, and stop retrying
                print(f"LLM test design failed ({ex.__class__.__name__}); using the built-in rules.", file=sys.stderr)
                use_llm = False
        passed, failed = agents.validation_agent(req, drafted if drafted is not None else agents.test_design_agent(req))
        cases += passed
        rejected += failed
    state = {"source": source, "requirements": reqs, "analysis": analysis, "cases": cases, "rejected": rejected, "usage": usage}
    save(out / "state.json", state)
    audit(out, "designed", source=source, requirements=[r["id"] for r in reqs], cases=len(cases), rejected=len(rejected), llm_calls=len(usage))
    return state


def approve(out: Path, reviewer: str, ids: list[str] | None = None) -> int:
    """Human gate. `ids` of None approves every pending case."""
    state = json.loads((out / "state.json").read_text(encoding="utf-8"))
    unknown = set(ids or []) - {c["id"] for c in state["cases"]}
    if unknown:
        raise ValueError(f"unknown case id(s): {', '.join(sorted(unknown))}")
    chosen = [c for c in state["cases"] if c["status"] == "pending" and (ids is None or c["id"] in ids)]
    for c in chosen:
        c["status"] = "approved"
    save(out / "state.json", state)
    audit(out, "approved", reviewer=reviewer, cases=[c["id"] for c in chosen])
    return len(chosen)


def _run_script(script: str) -> set[str]:
    """Run the generated tests and return the names that did not pass."""
    scope: dict = {"__name__": "generated_tests"}
    exec(compile(script, "generated_tests.py", "exec"), scope)  # safe here: fixed template, see automation_agent
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(scope["GeneratedTests"])
    result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    return {test.id().rsplit(".", 1)[-1] for test, _ in result.failures + result.errors}


def execute(out: Path, use_llm: bool = False, client=None) -> dict:
    """Coverage -> Automation -> run -> Defect -> RCA -> Reporting. Only approved cases are used."""
    import sampleapp
    state = json.loads((out / "state.json").read_text(encoding="utf-8"))
    reqs, commits, history = state["requirements"], load("commits.json"), load("defect_history.json")
    by_id = {r["id"]: r for r in reqs}
    approved = [c for c in state["cases"] if c["status"] == "approved"]
    if not approved:
        raise ValueError("no approved test cases; run `approve` first")

    script = agents.automation_agent(reqs, approved)
    (out / "generated_tests.py").write_text(script, encoding="utf-8")
    failed_names = _run_script(script)
    failures = []
    for c in approved:
        if "test_" + c["id"].replace("-", "_") in failed_names:
            fn = by_id[c["requirement"]]["function"]
            try:
                actual = getattr(sampleapp, fn)(c["value"])
            except Exception as ex:
                actual = ex.__class__.__name__
            failures.append({**c, "function": fn, "actual": actual})

    defects = agents.defect_agent(failures)
    for d in defects:
        req = by_id[d["failures"][0]["requirement"]]
        d["hypotheses"] = agents.rca_agent(d, req, commits, history)
        if use_llm:
            try:
                d["hypotheses"] = llm.hypotheses(d, req, commits, state["usage"], client) or d["hypotheses"]
            except Exception as ex:
                print(f"LLM root-cause analysis failed ({ex.__class__.__name__}); using the built-in rules.", file=sys.stderr)
                use_llm = False
        d["status"] = "awaiting engineer confirmation"  # second human gate

    coverage = agents.coverage_agent(reqs, state["cases"])
    summary = agents.reporting_agent(coverage, len(approved), len(failures), defects)
    result = {"source": state["source"], "summary": summary, "coverage": coverage, "defects": defects, "analysis": state["analysis"],
              "rejected": state["rejected"], "usage": state["usage"]}
    save(out / "state.json", state)
    save(out / "result.json", result)
    (out / "report.html").write_text(report.render(result), encoding="utf-8")
    audit(out, "executed", executed=len(approved), failed=len(failures), defects=len(defects))
    return result
