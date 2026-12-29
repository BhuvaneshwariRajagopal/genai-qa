"""Self-contained HTML report."""
from __future__ import annotations
from html import escape


def _table(head: list[str], rows: list[list]) -> str:
    th = "".join(f"<th>{escape(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{body or '<tr><td>None</td></tr>'}</table>"


def render(r: dict) -> str:
    s = r["summary"]
    priced = [u["usd"] for u in r["usage"] if u["usd"] is not None]
    cost = f"{len(r['usage'])} model call(s), ${sum(priced):.4f} priced" if r["usage"] else "Offline run: no model calls, no model cost."
    cards = [("Tests executed", s["executed"]), ("Failed", s["failed"]), ("Pass rate", f"{s['pass_rate']:.0%}"),
             ("Requirement coverage", f"{s['requirement_coverage']:.0%}"), ("Defect clusters", s["defects"])]
    defects = [[d["function"], d["category"], d["severity"], len(d["cases"]),
                " | ".join(f"{h['cause']} [{', '.join(h['evidence'])}]" for h in d["hypotheses"]), d["status"]] for d in r["defects"]]
    questions = [[a["requirement"], q] for a in r["analysis"] for q in a["questions"]]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Quality engineering run report</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:60rem;padding:0 1rem;color:#1b2430}}
.cards{{display:flex;flex-wrap:wrap;gap:.75rem}}.card{{border:1px solid #d5dbe5;border-radius:8px;padding:.75rem 1rem}}
.card b{{display:block;font-size:1.6rem}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #d5dbe5;padding:.4rem .6rem;text-align:left;vertical-align:top}}
.note{{background:#fff5da;border:1px solid #e8c766;border-radius:8px;padding:.75rem 1rem}}</style></head><body>
<h1>Quality engineering run report</h1>
<p class="note">Prototype on synthetic data. The sample application contains deliberate defects. These are not production results.</p>
<p>Requirements from: {escape(r["source"])}</p>
<div class="cards">{"".join(f'<div class="card">{escape(k)}<b>{escape(str(v))}</b></div>' for k, v in cards)}</div>
<h2>Defects and likely causes</h2>{_table(["Function", "Category", "Severity", "Failed cases", "Hypotheses [evidence]", "Status"], defects)}
<h2>Traceability</h2>{_table(["Requirement", "Title", "Approved cases", "Status"], [list(c.values()) for c in r["coverage"]])}
<h2>Open requirement questions</h2>{_table(["Requirement", "Question"], questions)}
<h2>Drafts rejected by the Validation Agent</h2>{_table(["Requirement", "Input", "Reason"], [[x.get("requirement"), x.get("value"), x["reason"]] for x in r["rejected"]])}
<h2>Model cost</h2><p>{escape(cost)}</p>
</body></html>
"""
