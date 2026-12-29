from __future__ import annotations
import argparse
import sys
from pathlib import Path

from . import orchestrator as o


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="qaeco", description="Multi-agent quality engineering prototype")
    ap.add_argument("command", choices=["design", "approve", "execute", "demo"])
    ap.add_argument("ids", nargs="*", help="case ids to approve (approve only)")
    ap.add_argument("--reviewer", help="name recorded in the audit log (approve only)")
    ap.add_argument("--all", action="store_true", help="approve every pending case")
    ap.add_argument("--llm", action="store_true", help="use Claude for test design and root-cause analysis")
    ap.add_argument("--out", type=Path, default=o.ROOT / "out")
    a = ap.parse_args(argv)

    try:
        if a.command in ("design", "demo"):
            s = o.design(a.out, a.llm)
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
