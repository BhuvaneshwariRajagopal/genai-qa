# Enterprise AI-Driven Quality Engineering Transformation

**Technical design (reference architecture)**

> This is a proposed design. Only a small prototype exists in this repository; section 3.1 describes what it does today. Capacity figures are a simulated scenario, percentages are pilot targets, and there are no validated production results.

## 1. Business case

Manual test preparation, repetitive regression, defect analysis and report writing slow releases and leave little time for exploratory and risk-based testing.

**Scenario: 100 QA engineers**

| Measure | Value | Basis |
|---|---|---|
| Monthly QA capacity | 16,000 hrs | 100 engineers × 160 hrs |
| Repetitive effort baseline | 4,800 hrs a month | Assumed 30% of capacity |
| Capacity released | 1,440 hrs a month | Assumed 30% reduction of the baseline |
| Annual capacity released | 17,280 hrs | 1,440 × 12 (9% of total capacity) |

The released figure must be **net of the time engineers spend reviewing AI output**. The pilot measures both. Released capacity is not a cash saving unless it is redeployed, absorbs growth without hiring, or is removed from cost.

## 2. Scope

**In scope:** story drafting, requirement analysis, test design, traceability, script drafting, defect classification, root-cause analysis, execution reporting, output validation.

**Out of scope:** automatic merge of generated code, automatic release decisions, automatic closure of defects. Existing quality gates do not change.

## 3. Architecture

| Layer | Components |
|---|---|
| User interaction | QA Portal, Jira, Confluence, Executive Dashboard |
| AI orchestration | QA Orchestrator, agent coordination, human approval |
| Agents | Story, Requirement, Test Design, Coverage, Automation, Defect, RCA, Reporting, Validation |
| Enterprise AI intelligence | LLMs, RAG, embeddings, vector database, enterprise knowledge base |
| Engineering execution | Playwright, Selenium, API testing, Jenkins, GitLab CI/CD |
| Governance, security, observability (all layers) | RBAC, audit logs, model monitoring, cost tracking, human review |

### 3.1 As built (prototype)

A command-line Python program. It reads Jira Cloud and calls the Claude API; everything else is local files and a local demo app.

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

| Path | Command | Model use | Check in code | Human gate | Output |
|---|---|---|---|---|---|
| Rule pipeline | `design`, `approve`, `execute` | None by default; optional with `--llm` | Case must match the requirement's rule | QA approval before anything runs | `out/report.html` |
| Acceptance criteria | `scenarios` | One call per story | Case must quote the story and have steps and an expected result | Review of the CSV (not enforced by the program) | `out/scenarios.csv`, `out/scenarios.json` (with open questions) |
| Demo app API tests | `apptest-design`, then `apptest-run` | One call per design | Only known actions and status codes; the model returns data, not code | `apptest-run --reviewer` | `out/apptest_report.html` |
| Story agent | `story`, then `story-create` | One call per draft | Summary and at least one criterion; a draft is created only once | `story-create --reviewer`; the draft can be edited first | A Jira Story, linked "Relates" to its feature |

- **Demo app API tests:** `apptest-design` turns KAN-1 and KAN-3 scenarios into steps (data, not code); `apptest-run --reviewer` runs them against the local `demoapp`. It checks status codes only and has no defect clustering or root-cause step.
- **Modules:** `jira.py` (REST client), `scenarios.py`, `stories.py`, `apptests.py`, `llm.py` (model calls), `orchestrator.py`, `agents.py`, `report.py`.
- **Model:** `claude-opus-5-6` for every call, overridable with `QAECO_MODEL`. The models in section 5 are proposals for the target design.
- **Configuration:** environment variables, or a `.env` file that Git ignores. Variables already set in the terminal take precedence.
- **Writes to Jira:** only `story-create`. It does not write test cases, results or defects back.
- **Audit:** `out/audit.jsonl` records designs, approvals, runs, scenario drafts and created stories. The reviewer name is typed in, not authenticated.
- **Not yet built:** authentication and roles, redaction of story text before it is sent to the model, retrieval, CI triggers, and execution of the drafted manual cases.

### Flow

0. Optional: a developer or QA engineer describes a need; the Story Agent drafts a story → **named approval** → created in Jira.
1. A story or BRD reaches the orchestrator from a Jira or Confluence webhook, or from the QA Portal.
2. Requirement Agent → Test Design Agent → Validation Agent → **QA approval** → published to Xray or Zephyr.
3. Coverage Agent maps approved cases to requirements and lists gaps.
4. Automation Agent drafts scripts for approved cases → Validation Agent → **pull request review** → CI.
5. CI runs the suite. Failures go to the Defect Agent, then to the RCA Agent for unexplained or recurring ones.
6. **Engineer confirms** the defect and cause. Reporting Agent publishes the run summary and KPIs.

## 4. Orchestration

The orchestrator is **ordinary code, not a model**. It is a durable workflow (for example Temporal, or a queue with a state table) that owns sequencing, retries, approval states and the audit record. The order of steps is known in advance, so code gives predictable, testable and auditable behavior. A small model is used only to route free-text requests from the portal.

Two agents need open-ended tool use: Automation (read the repository, write, run, fix) and RCA (search logs, commits and past defects). Each runs as a bounded loop with a step limit, a token budget and a sandbox with no production access. The other seven are single model calls with structured output.

**Hosting choice for the two loops:** a self-hosted loop on the Claude API keeps code and logs inside the enterprise boundary and is the default here. Claude Managed Agents (beta) removes the hosting work, but keeps session history until deleted and is not eligible for Zero Data Retention, so it needs a security decision first.

## 5. Agent specifications

| Agent | Input | Output | Model | Human gate | Quality measure |
|---|---|---|---|---|---|
| Story | One-sentence need, parent feature | Developer or QA story with acceptance criteria and questions | Claude Sonnet 5.6 | Requester approves before it is created | Drafts created without major edit |
| Requirement | BRD, user story | Testable conditions, ambiguities, questions | Claude Sonnet 5.6 | BA or QA answers questions | Ambiguities confirmed useful |
| Test Design | Conditions, domain context | Scenarios and cases, each linked to a requirement | Claude Sonnet 5.6 | QA lead approves | Acceptance rate without major edit |
| Coverage | Requirements, cases, run history | Traceability matrix, gap list | Claude Sonnet 5.6; matrix built in code | QA lead reviews gaps | Missed gaps against expert sample |
| Automation | Approved case, repository, page objects | Script in a branch | Claude Sonnet 5.6, escalating to Claude Opus 5.6 after failed attempts | Pull request review | First-run pass rate, flakiness |
| Defect | Failure, defect text, history | Category, severity suggestion, duplicate cluster | Claude Haiku 5.5 | Triage confirms | Precision and recall per category |
| RCA | Logs, traces, recent commits | Ranked hypotheses with evidence | Claude Opus 5.6 | Engineer confirms cause | Correct cause in top three |
| Reporting | Run results, KPIs | Summary and risk notes; numbers computed in code | Claude Sonnet 5.6 | QA lead before distribution | Factual errors per report |
| Validation | Any generated asset plus its sources | Pass or fail with reasons and evidence IDs | Claude Sonnet 5.6, in a separate context from the author | Failures go to a person | Defective assets caught on a seeded set |

The Validation Agent is a filter, not an approver. It never replaces a human gate.

Model choices are starting points. Confirm each with an evaluation on the pilot application, and re-check model names, prices and features before building.

### Interface rules

- Every agent returns JSON that matches a versioned schema (structured outputs). Invalid or incomplete responses are discarded and retried; after two failures the item goes to a person.
- Check the response stop reason before using output, including refusals.
- Each asset carries: source requirement IDs, retrieved document IDs, model ID, prompt version, reviewer and decision.

## 6. Knowledge and retrieval (RAG)

**Sources:** requirements, approved test cases, automation repository, defect history, runbooks, coding standards.

**Pipeline:** connectors → redact personal data and secrets → chunk by structure (story, test case, function, incident) → embed → vector database.

- Hybrid search (keyword and semantic) with re-ranking, because error codes and IDs need exact matches.
- Source permissions are copied into the index and filtered **before** retrieval.
- Anthropic does not provide an embedding model. Choose a third-party or self-hosted one (for example Voyage AI, or an open model inside the network), and plan for re-indexing if it changes.
- Only approved assets return to the knowledge base, so unreviewed output is never reused as fact.

pgvector is enough for the pilot. Move to OpenSearch or a dedicated store if scale or search needs require it.

## 7. Integrations

| System | Direction | Access |
|---|---|---|
| Jira, Xray or Zephyr | Read stories; create approved stories; write approved cases and defect links | Service account, limited to pilot projects |
| Confluence | Read | Space allow-list |
| Git (GitLab) | Read; push to branches only | No push to protected branches |
| Jenkins, GitLab CI/CD | Trigger test jobs; read results | No deploy permission |
| Log and trace platform | Read | Non-production first; redacted |

## 8. Security and governance

- **Identity:** single sign-on and role-based access. Agents act with the narrowest role for their step, never with a user's full rights.
- **Prompt injection:** treat stories, logs and documents as untrusted data. Keep tools on an allow-list, sandbox execution, block network egress by default, and require approval for anything that writes.
- **Data:** agree the model endpoint, region and retention terms before any project data is sent. Some models require 30-day retention, which may conflict with a zero-retention policy.
- **Audit:** append-only record of input references, output, model, prompt version, tool calls and approver.
- **Change control:** prompts and schemas are versioned in Git. A model or prompt change must pass the evaluation set before release.

## 9. Observability and cost

**Monitor:** acceptance rate, edit distance, review time, escaped defects, latency, schema failures, refusals, tokens and cost per agent, project and accepted asset.

### Illustrative model spend

Volumes are assumptions, to be replaced with pilot data. Prices are Claude API list prices as cached on 10 December 2026 (USD per million input / output tokens): Haiku 5.5 $0.10 / $0.50 for prompts up to 100K tokens, Sonnet 5.6 $2 / $10, Opus 5.6 $4 / $20.

| Agent | Tasks a month | Tokens per task (in / out, thousands) | USD a month |
|---|---|---|---|
| Requirement | 600 | 20 / 3 | 42 |
| Test Design | 600 | 25 / 6 | 66 |
| Coverage | 600 | 20 / 2 | 36 |
| Automation (Sonnet) | 1,500 | 150 / 10 | 600 |
| Automation escalations (Opus) | 150 | 150 / 10 | 120 |
| Defect | 2,000 | 6 / 0.5 | 2 |
| RCA | 300 | 150 / 8 | 228 |
| Reporting | 200 | 30 / 3 | 18 |
| Validation | 3,300 | 15 / 1 | 132 |
| Request routing (Haiku) | 5,000 | 4 / 0.3 | 3 |
| **Total** | | | **about 1,250** |

The table does not include the Story Agent, whose volume is unknown.

That is about **USD 15,000 a year** before retries, evaluation runs or discounts. It excludes embeddings, vector database, hosting and support. Real agent loops can use several times more tokens than assumed, so set per-task token budgets and monthly alerts per project.

**Cost levers, in order:** prompt caching of stable instructions and repository context; the Batch API (50% price) for overnight work such as bulk classification; lower effort settings where evaluations hold; only then a cheaper model.

## 10. Delivery plan

| Phase | Weeks | Deliverables | Exit criteria |
|---|---|---|---|
| Assess | 1–3 | Baseline of effort, cycle time, coverage; pilot application; security approval | Baseline signed off |
| Pilot | 4–10 | Requirement, Test Design, Coverage, Validation agents; approval workflow | Acceptance rate ≥ 70%; net time saved is positive |
| Automate | 11–18 | Automation, Defect, RCA agents; CI integration | Scripts stable in CI; correct cause in top three ≥ 60% |
| Scale | 19–26 | Reporting and dashboard; more applications; playbooks | Targets reviewed against baseline; go or no-go per application |

**Workstreams:** platform and integrations; agents and evaluation; knowledge base; security and governance; adoption and training.

**Key dependencies:** Jira and repository access, quality of existing requirements, a stable test environment, security approval of the model endpoint.

## 11. Targets and risks

**Pilot targets (not results):** 40% less test preparation effort, 30% faster regression cycles, 20% better requirement coverage, 30% less repetitive effort overall.

| Risk | Mitigation |
|---|---|
| Plausible but wrong tests | Validation Agent, mandatory review, acceptance tracking |
| Review time cancels the savings | Measure net time from week one; stop or narrow agents that do not pay off |
| Poor requirements in, poor tests out | Requirement Agent raises questions before design starts |
| Flaky generated scripts | Repeated CI runs before merge; quarantine |
| Reviewers approve without reading | Sampled second review; seeded errors |
| Data exposure | Redaction, approved endpoints, access filtering |

## 12. Program leadership dimensions

| Dimension | Program responsibility |
|---|---|
| Business strategy | Identify QA inefficiencies and set the business case |
| Technology strategy | Select models, orchestration, retrieval and automation architecture |
| Program execution | Manage workstreams, dependencies, milestones and integrations |
| AI governance | Set human-in-the-loop controls, security and quality assurance |
| Business outcomes | Measure productivity, release speed, coverage and operating cost |
