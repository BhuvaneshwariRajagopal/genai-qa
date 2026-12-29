from __future__ import annotations
import argparse
import sys
from pathlib import Path

from . import apptests, jira, orchestrator as o, scenarios, stories


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="qaeco", description="Multi-agent quality engineering prototype")
    ap.add_argument("command", choices=["design", "approve", "execute", "demo", "scenarios", "story", "story-create", "apptest-design", "apptest-run"])
    ap.add_argument("ids", nargs="*", help="case ids (approve) or the need in one sentence (story)")
    ap.add_argument("--type", choices=["dev", "qa"], help="kind of story (story only)")
    ap.add_argument("--feature", help="Jira key the story belongs to, such as KAN-3 (story only)")
    ap.add_argument("--reviewer", help="name recorded in the audit log (approve only)")
    ap.add_argument("--all", action="store_true", help="approve every pending case")
    ap.add_argument("--llm", action="store_true", help="use Claude for test design and root-cause analysis")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--jira", metavar="JQL", help="read requirements from Jira Cloud (design only)")
    src.add_argument("--jira-file", type=Path, help="read requirements from a saved Jira search response")
    ap.add_argument("--out", type=Path, default=o.ROOT / "out")
    a = ap.parse_args(argv)

    if a.jira and a.command not in ("design", "scenarios"):
        ap.error("--jira works with design and scenarios only, so real stories are never auto-approved")
    if a.jira_file and a.command not in ("design", "demo", "scenarios"):
        ap.error("--jira-file works with design, demo and scenarios only")
    if a.command == "scenarios" and not (a.jira or a.jira_file):
        ap.error("scenarios needs --jira or --jira-file")

    try:
        jira.load_env(o.ROOT / ".env")
        if a.command == "story":
            if not (a.ids and a.type and a.feature):
                ap.error('story needs a sentence, --type dev|qa and --feature KEY')
            d = stories.draft(" ".join(a.ids), a.type, a.feature, a.out)
            print(f"DRAFT, not yet in Jira: {stories.PREFIX[d['kind']]}: {d['summary']}\n{d['story']}")
            for c in d["acceptance_criteria"]:
                print(f"  - {c}")
            for q in d["questions"]:
                print(f"  ? {q}")
            print(f"Edit {a.out / 'story_draft.json'} if needed, then: python -m qaeco story-create --reviewer \"your name\"")
        if a.command == "story-create":
            if not a.reviewer:
                ap.error("story-create needs --reviewer")
            d = stories.create(a.out)
            o.audit(a.out, "story-created", reviewer=a.reviewer, key=d["created"], feature=d["feature"])
            print(f"created {d['created']}, linked to {d['feature']}")
        if a.command == "apptest-design":
            r = apptests.design(a.out)
            print(f"{len(r['tests'])} API tests drafted, {len(r['skipped'])} cases not automatable -> {a.out / 'api_tests.json'}")
            print('Review it, then: python -m qaeco apptest-run --reviewer "your name"')
        if a.command == "apptest-run":
            if not a.reviewer:
                ap.error("apptest-run needs --reviewer")
            r = apptests.run(a.out)
            o.audit(a.out, "apptest-run", reviewer=a.reviewer, run=len(r["results"]), failed=r["failed"])
            print(f"ran {len(r['results'])}, failed {r['failed']}, not automated {len(r['skipped'])} -> {a.out / 'apptest_report.html'}")
            for x in r["results"]:
                if x["failure"]:
                    print(f"  {x['scenario_id']} {x['title']}: {x['failure']}")
        if a.command == "scenarios":
            issues = jira.search(a.jira) if a.jira else jira.load_file(a.jira_file)
            r = scenarios.design(jira.requirements(issues))
            path = scenarios.write(a.out, r)
            o.audit(a.out, "scenarios", cases=len(r["cases"]), rejected=len(r["rejected"]), llm_calls=len(r["usage"]))
            print(f"{len(r['cases'])} test cases drafted for review, {len(r['rejected'])} rejected by validation -> {path}")
            for q in r["questions"]:
                print(f"  {q['requirement']}: {q['question']}")
        if a.command in ("design", "demo"):
            reqs, source = None, "sample data"
            if a.jira:
                reqs, source = jira.requirements(jira.search(a.jira)), f"Jira: {a.jira}"
            elif a.jira_file:
                reqs, source = jira.requirements(jira.load_file(a.jira_file)), f"Jira export: {a.jira_file.name}"
            s = o.design(a.out, a.llm, reqs=reqs, source=source)
            print(f"{len(s['cases'])} test cases awaiting approval, {len(s['rejected'])} rejected by validation")
            for q in (f"  {x['requirement']}: {q}" for x in s["analysis"] for q in x["questions"]):
                print(q)
            if a.command == "design":
                for c in s["cases"]:
                    print(f"  {c['id']:<22} input {c['value']:>5} -> {c['expected']}")
        if a.command == "approve":
            if not a.reviewer or bool(a.ids) == a.all:
                ap.error("approve needs --reviewer and either case ids or --all")
            print(f"approved {o.approve(a.out, a.reviewer, a.ids or None)} case(s)")
        if a.command == "demo":
            print("DEMO ONLY: approving every case without review")
            o.approve(a.out, "demo-auto-approval")
        if a.command in ("execute", "demo"):
            r = o.execute(a.out, a.llm)
            s = r["summary"]
            print(f"ran {s['executed']}, failed {s['failed']}, coverage {s['requirement_coverage']:.0%} -> {a.out / 'report.html'}")
            for d in r["defects"]:
                print(f"  {d['severity']:<6} {d['function']}: {d['hypotheses'][0]['cause'] if d['hypotheses'] else 'cause unknown'}")
    except (ValueError, FileNotFoundError) as ex:
        print(f"error: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
