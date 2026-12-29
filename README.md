# AI-Driven Quality Engineering (working prototype)

A runnable prototype of the pipeline behind *Enterprise AI-Driven Quality Engineering Transformation*:

```
Requirements -> Test design -> Validation -> QA APPROVAL -> Automation -> Run
             -> Defect clustering -> Root-cause hypotheses -> ENGINEER CONFIRMS -> Report
```

> **Prototype on synthetic data.** The requirements, commits, defect history and system under test are
> invented, and the sample application contains two deliberate defects. Finding them shows that the
> pipeline works. It is **not** evidence of accuracy or savings on a real project.

## Run it

No packages or API key needed (Python 3.10+).

```powershell
python -m qaeco design                                  # draft cases, then stop for review
python -m qaeco approve --all --reviewer "your name"    # or list case ids
python -m qaeco execute                                 # writes out/report.html
python -m qaeco demo                                    # all three, auto-approved (demo only)
python -m unittest discover -s tests -v
```

Optional test design and root-cause analysis by Claude:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1                              # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
python -m qaeco design --llm
```

The model is `claude-opus-5-6`; set `QAECO_MODEL` to change it. If a call fails, the built-in rules are used.
The model path is covered by tests with a stand-in client; it has not been run against the live API.

## What is implemented

| Agent | In this prototype | In the target design |
|---|---|---|
| Requirement | Flags vague words and missing rules | Model reads BRDs and stories |
| Test Design | Boundary rules, or `--llm` | Model with retrieved context |
| Validation | Checks every case against the requirement's rule | Also a separate model review |
| Coverage | Requirement-to-case traceability | Plus run history |
| Automation | `unittest` script from a fixed template | Playwright, Selenium, API scripts |
| Defect | Clusters failures by function and type | Model classification, duplicate detection |
| RCA | Rules plus keyword match, or `--llm` | Logs, traces, vector search |
| Reporting | Metrics computed in code, HTML report | Dashboard and narrative summary |

The orchestrator is plain code. It keeps state in `out/state.json` and an audit trail in `out/audit.jsonl`.

Not included: Jira, Confluence or CI integrations, a vector database, role-based access, authentication.

Full target architecture: [docs/technical-design.md](docs/technical-design.md).
