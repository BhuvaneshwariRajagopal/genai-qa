# AI-Driven Quality Engineering (working prototype)

A runnable prototype of the pipeline behind *Enterprise AI-Driven Quality Engineering Transformation*:

```
Requirements -> Test design -> Validation -> QA APPROVAL -> Automation -> Run
             -> Defect clustering -> Root-cause hypotheses -> ENGINEER CONFIRMS -> Report
```

> **Prototype on synthetic data.** The requirements, commits, defect history and system under test are
> invented, and the sample application contains two deliberate defects. Finding them shows that the
> pipeline works. It is **not** evidence of accuracy or savings on a real project.

## Architecture

A command-line Python program with four paths. Model output is treated as data, and a person approves before tests run or anything is written to Jira.

```mermaid
flowchart LR
    J[(Jira Cloud)]
    subgraph Rules["Rule pipeline: design, approve, execute"]
        R[Function and Rule lines] --> D[Test design and validation] --> A{{QA approval}} --> X[Automation and run] --> C[Defect, RCA, report]
    end
    subgraph Text["Acceptance criteria: scenarios"]
        S[Claude drafts manual cases] --> V[Quote check] --> CSV[CSV for review]
    end
    subgraph New["Story agent: story, story-create"]
        I[One-sentence need] --> M[Claude drafts story] --> H{{Named approval}}
    end
    subgraph App["Demo app API tests: apptest-design, apptest-run"]
        P[Claude turns scenarios into steps] --> Q{{Named approval}} --> T[Run steps] --> U[Pass or fail report]
    end
    CSV -->|KAN-1 and KAN-3 cases, from scenarios.json| P
    T <-->|HTTP on this machine| W[(demoapp)]
    J -->|read| R
    J -->|read| S
    J -->|read feature| M
    H -->|create Story and link| J
```

| Path | Commands | Needs a Claude API key | Output |
|---|---|---|---|
| Rule pipeline | `design`, `approve`, `execute` | No (optional with `--llm`) | `out/report.html` |
| Test cases from acceptance criteria | `scenarios` | Yes | `out/scenarios.csv` |
| Story agent | `story`, `story-create` | Yes | A Jira story linked to its feature |
| Demo app API tests | `apptest-design`, `apptest-run` | Yes, for design | `out/apptest_report.html` |

The rule pipeline tests `sampleapp` (Python functions). The API tests run against `demoapp` (a local web app). Neither connects to a real application.

| Folder or file | Contents |
|---|---|
| `qaeco/` | `orchestrator.py`, `agents.py` (rule pipeline), `jira.py`, `scenarios.py`, `stories.py`, `apptests.py`, `llm.py`, `report.py` |
| `sampleapp/`, `demoapp/` | Systems under test, each with deliberate defects |
| `data/` | Invented requirements, commits and defect history |
| `out/` | Results and audit log (not committed) |

## Run it

The rule pipeline below needs no packages or API key (Python 3.10+).

```powershell
python -m qaeco design                                  # draft cases, then stop for review
python -m qaeco approve --all --reviewer "your name"    # or list case ids
python -m qaeco execute                                 # writes out/report.html
python -m qaeco demo                                    # all three, auto-approved (demo only)
python -m unittest discover -s tests -v
```

## Requirements from Jira

Try it without a Jira account, using a saved response:

```powershell
python -m qaeco design --jira-file data/jira_sample.json
```

With Jira Cloud (read-only). Create an API token in your Atlassian account settings, and keep it out of the repository:

```powershell
Copy-Item .env.example .env      # then fill in your site, email and token; git ignores .env
python -m qaeco design --jira "project = QA AND issuetype = Story"
```

The token is stored in plain text in `.env`, so keep that file on your machine only. Environment variables set in the terminal take precedence over it.

A story is testable when its description holds lines like these. Anything else becomes a question, not a test.

```
Function: refund_decision
Input: amount
Rule: 1 to 500 => auto_approved
```

`Function` must name a function in the system under test (`sampleapp`). With `--llm`, story text is sent to the model, so use it only where your data policy allows.

The import has stand-in tests and has been run once against a live Jira Cloud project.

## Test cases from acceptance criteria

Write acceptance criteria in plain English in the story description; no `Function` or `Rule` lines are needed.

```powershell
python -m qaeco scenarios --jira "project = QA"
```

Claude drafts functional test cases (steps and expected results) into `out/scenarios.csv` for you to review. Cases that do not quote the story are rejected, and unclear points come back as questions. These are manual cases: nothing runs them.

This needs Claude API access (below, or `ANTHROPIC_API_KEY` in `.env`) and sends story text to the model, so use it only where your data policy allows. Criteria kept in a separate Jira custom field are not read yet. Has stand-in tests and has been run once against the live API; the quality of the drafted cases has not been measured. If your API key is not tied to a workspace, also set `ANTHROPIC_WORKSPACE_ID`.

## Story agent

Describe a need in one sentence; the agent drafts a developer or QA story under an existing feature.

```powershell
python -m qaeco story "Customers can attach a screenshot to a request" --type dev --feature KAN-3
python -m qaeco story-create --reviewer "your name"   # after reading, and editing out/story_draft.json if needed
```

Nothing is written to Jira until `story-create`. The sentence and the feature's text are sent to the model.

## Demo web app and API tests

`demoapp` is a small login and service request portal with two deliberate defects. View it with `python -m demoapp` at http://127.0.0.1:8000.

```powershell
python -m qaeco apptest-design                         # Claude turns the KAN-1 and KAN-3 scenarios into API steps
python -m qaeco apptest-run --reviewer "your name"     # after reviewing out/api_tests.json
```

`apptest-design` needs `out/scenarios.json` and Claude API access. The tests run only against the demo app, on your machine.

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

Not included: writing test results back to Jira, Confluence or CI integrations, a vector database, role-based access, authentication.

Full target architecture: [docs/technical-design.md](docs/technical-design.md).
