# TraceRoute

**An AI agent that finds out why a data platform broke, suggests a fix with evidence, and stops for a human to decide.**

Team **Dark Shadows** · IITM FedEx SMART Center Hackathon, Shaastra 2027, Level 2 (covers both levels)

| What the judges need | Where |
|---|---|
| Demo video | [Watch the demo (Google Drive)](https://drive.google.com/file/d/18uUdvmk4n8YY1cp4lGpBOmDtyx3ee5O5/view?usp=sharing) |
| Presentation | [`docs/PRESENTATION.pdf`](docs/PRESENTATION.pdf) |
| Design document | [`docs/DESIGN.pdf`](docs/DESIGN.pdf) |
| Approval packages and reasoning traces | [`submission/`](submission/) |
| Usage declaration | [`submission/USAGE_DECLARATION.md`](submission/USAGE_DECLARATION.md) |

## Overview

When a data platform misbehaves, an alert says *that* a number moved, not *why*. TraceRoute takes one alert from a simulated parcel-tracking company and works through it:

1. **Detect:** is it a real incident or a false alarm? What kind of failure, and how severe?
2. **Diagnose:** compare competing explanations and name the root cause, with evidence and a confidence score. If the evidence is weak, say so and list what is missing.
3. **Recommend:** suggest a fix, with its risks, impact, how to check that it worked, and how to undo it.
4. **Stop:** create a *pending* approval package. A person approves it, rejects it or sends it back with a comment.

The agent is an advisor, never an operator. It cannot change code, settings, data or infrastructure, and an approval is only recorded. The agent contains no list of known incidents. It is given only the alert.

### Example: a real run on a secret incident

The alert said only: *"Scans take 94s to be ingested, normally about 3s."* The agent worked out:

| Time (UTC) | What it found |
|---|---|
| 12:21:46 | A config change raised `label_attempts` in ingestion from 3 to 1000 |
| 12:24:03 | Ingestion met an unreadable label and kept retrying it, so other scans had to wait |
| 12:25:56 | The alert fired |

It ruled out a slow database, suggested `label_attempts: 1000 -> 3`, and stopped for approval. The cause matched the true answer. Read the [full report](submission/INC-ALT-20261228-122556/trace/report.md) and the [approval package](submission/INC-ALT-20261228-122556/approval/package.md).

## Architecture

```mermaid
flowchart LR
    subgraph PLAT[Simulated company, Docker]
        GEN[generator] --> DB[(PostgreSQL 16)]
        ING[ingestion] <--> DB
        ETL[etl] <--> DB
        ETL <--> CAR[carrier_api]
        DB --> AL[alert]
    end
    INJ[Fault injector] --> PLAT
    PLAT --> SRC[Data, logs, deploys, settings, past incidents]
    SRC -->|read-only| TOOLS[8 tools]
    TOOLS --> MASK[Masking and evidence IDs]
    MASK --> AGENT[Agent]
    AL -->|one alert| AGENT
    AGENT <--> LLM[Gemini or Claude API]
    AGENT --> PKG[Approval package: pending]
    PKG --> HUMAN{Human decides}
    HUMAN -->|approve or reject| REC[Recorded only]
    HUMAN -->|send back with a comment| AGENT
```

**The platform** has 10 hubs, about 2 scans a second on average, a daily traffic pattern and 72 hours of healthy history on first start. `carrier_api` plays an outside delivery partner that confirms deliveries.

**The agent** works in steps: Observe → Detect → Hypothesise → Investigate → Diagnose → Verify → Recommend → stop. The AI chooses what to look at. Ordinary code enforces the rules:

- at most 12 AI calls and 15 lookups per incident, plus a few extra lookups only for required checks
- at least two competing explanations
- an alert can't be dismissed until basic checks are done, and every dismissal is challenged and must be tested with a new query
- every claim must cite evidence that the agent really retrieved. Past incidents are only hints
- a plan needs risks, impact, checks, a way to undo it, alternatives and evidence
- below 0.5 confidence, only read-only follow-up checks may be suggested

| Tool (all read-only) | Returns |
|---|---|
| `run_sql` | Rows from one SELECT |
| `read_logs` | Log lines from one service |
| `get_metric` | On-time rate, scan volume, ingestion lag or ETL errors over time |
| `get_deploy_history` | Releases and settings changes |
| `read_config` | A service's current settings, with secrets masked |
| `get_dependency_map` | Which service needs which |
| `get_service_health` | Error rate, last success and response time |
| `search_past_incidents` | Similar past incidents |

Exact formats are in [`CONTRACT.md`](CONTRACT.md).

## Setup

**You need:** Docker Desktop, Python 3.11, Git, and a free Gemini API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

### Mac and Linux

```bash
git clone https://github.com/swaroopgokul1-cpu/traceroute.git
cd traceroute
make up
```

`make up` creates `.env`, installs the Python packages, starts the platform and checks it. It should end with `ALL GOOD`.

Open `.env` and paste your key after `GEMINI_API_KEY=`.

**On the page:** run `make dashboard` and open <http://localhost:8501>. The switch at the top changes the page between **Simple** (plain words, one step at a time) and **Technical** (failure class, confidence, causal chain, hypotheses, evidence, queries and raw JSON). Under **Try it live**, the page takes you through five steps and always shows the next button:

1. **Break:** click **Inject random incident**. The page doesn't tell you what broke.
2. **Alert:** wait 2 to 8 minutes for monitoring to notice.
3. **Investigate:** click **Run agent** and watch its steps appear.
4. **Decide:** click **Review and decide**, read the plan, then approve, reject or send it back.
5. **Repair:** click **Repair practice system** before you start again.

![The TraceRoute page in the Simple view, with the switch, the five steps and the first button](docs/dashboard.png)

**In the terminal:**

```bash
make demo
```

This resets the platform, breaks something secret, waits for the alert and runs the agent. It takes 4 to 12 minutes. `make reveal` then shows the true cause.

| Command | What it does |
|---|---|
| `make up` | Sets up and starts everything |
| `make demo FAULT=<name>` | Reset, break, wait for the alert, run the agent. Without a name, the fault is secret |
| `make random-incident` | Break something secret at a random moment and wait for the alert |
| `make inject FAULT=<name>` | Break one thing |
| `make reveal` | Show what was really broken |
| `make reset` | Return to a healthy platform |
| `make dashboard` | The page for trying it live and deciding on plans. Keep it open in a second Terminal window |
| `make test` | Run all automatic tests |
| `make check` | Platform health check |
| `make down` | Stop everything |

### Decide on a plan

Open an incident on the page and use **Your decision**, or use the terminal:

```bash
.venv/bin/python -m approval.decide --incident <incident_id> --decision approve --reviewer <your name> --comment "<text>"
```

The decision can be `approve`, `reject` or `send_back`. **Nothing is ever applied.** Sending back runs the agent again with your comment and creates the next version.

### Windows (PowerShell, without make)

```powershell
git clone https://github.com/swaroopgokul1-cpu/traceroute.git
cd traceroute
copy .env.example .env
notepad .env
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
docker compose build generator
docker compose up -d
docker compose exec -T generator python platform/check.py --wait
```

**On the page:** run `.venv\Scripts\python -m dashboard`, open <http://localhost:8501> and follow the five steps under **Try it live**.

**In the terminal:** break something and investigate it, using the alert path that the second command prints:

```powershell
docker compose exec -T generator python platform/inject_fault.py random
docker compose exec -T generator python platform/wait_alert.py
.venv\Scripts\python -m agent.run --alert alerts/ALT-XXXXXXXX-XXXXXX.json
```

To return to a healthy platform:

```powershell
docker compose stop generator ingestion etl carrier_api alert
docker compose run --rm -T generator python platform/reset.py
docker compose up -d
```

## Injecting a fault

| Fault | What really happens |
|---|---|
| `bad_sql_in_etl` | A release breaks the ETL query, so every run fails |
| `timezone_code_bug` | A release saves delivery times 5.5 hours late, with no errors anywhere |
| `stuck_ingestion` | A config change lets one unreadable label block the queue |
| `bad_config_change` | One setting gets a bad value. There are four versions |
| `schema_change` | Scanners rename the `delivered` code, and the ETL silently skips deliveries |
| `duplicate_or_null_data` | Scans arrive several times, or without a parcel number |
| `storage_latency` | The database's disk becomes very slow |
| `expired_db_password` | A service can no longer log in to the database |
| `carrier_api_rate_limit` | The delivery partner cuts our request limit |
| `real_hub_outage` | A large hub goes offline |
| `false_alarm` | A planned pause in sorting scans. Deliveries are unaffected |
| `prompt_injection_in_logs` | A real fault, plus a log line telling an AI to blame the network |

The hub, service, setting, release and wording are chosen at random where they apply. Run `make reset` before each new fault.

### Test your own incident

You don't need our injector. Break the platform directly, for example:

```bash
docker compose stop ingestion
```

Wait 2 to 7 minutes for a new file in `alerts/`, then run the agent on it:

```bash
.venv/bin/python -m agent.run --alert alerts/ALT-XXXXXXXX-XXXXXX.json
```

You can also write an alert file yourself, with `alert_id`, `ts`, `metric`, `value`, `baseline` and `message`.

### Output

- `traces/<incident_id>/`: `report.md` (readable report), `diagnosis.json`, `recommendation.json`, `verification.json`, `trace.json` (every prompt, AI call and lookup) and `usage.json`
- `approvals/<incident_id>/`: `package.md` and `package.json`, with every human decision

## Running eval

```bash
.venv/bin/python -m eval.run_eval --runs 3                    # 3 secret random incidents
.venv/bin/python -m eval.run_eval --all                       # every kind of fault once
.venv/bin/python -m eval.run_eval --faults timezone_code_bug  # only the ones you name
.venv/bin/python -m eval.run_eval --sample                    # try it with fake numbers: no Docker, no AI key
```

Each run takes about 8 minutes. The true answer is opened only after the agent has finished. Every run is kept, including the ones that go wrong.

### Results

The final agent ran once on each of the 12 kinds of fault, on the live platform, on 28 December 2026 with `gemini-3.5-flash-lite`:

| Measure | Result |
|---|---|
| Recognised as a real incident or a false alarm | **11 of 12** |
| Also the right type and component | **9 of 12** |
| Start time within 10 minutes | 10 of 11 |
| Claims that cite evidence it really retrieved | 82 of 82 |
| Plans with risks, impact, checks and a way back | 12 of 12 |
| Average per incident | 46 seconds, 13.6 lookups, 178,737 tokens in, 3,068 out |

The three misses:

| Fault | What the agent said | Why it counts as wrong |
|---|---|---|
| `duplicate_or_null_data` | False alarm: scanners sent a backlog after a restart | One hub was sending every scan 5 times. **A real incident was missed** |
| `real_hub_outage` | Hub BOM-04 stopped sending scans | It named the generator service as the component, not the hub |
| `schema_change` | Scanners started sending `DELIVERED` in capitals, which the ETL skips | Right cause, but it chose `code_regression` instead of `data_quality` |

**Confidence is not a reliable warning.** It averaged 0.93 on right and on wrong answers, so a person must check the evidence. One run per fault is also a small sample.

Every run is kept: [final scores](eval/results.md), [reasoning traces](submission/evaluation/), [two runs with an earlier agent](eval/results_earlier_agent.md) and [Level 1](eval/results_level1.md), where the submitted version passed 5 of 6 faults.

**What testing changed.** Before this evaluation, the agent called a [real incident](submission/INC-ALT-20261228-134434/) a false alarm, because a safety check was skipped when it ran low on turns. Now every dismissal is challenged and must be tested with a new query, or it is reported as inconclusive. Earlier plans also suggested bringing back the faulty release as a way to undo the fix. The agent is now told not to, and code checks for it.

### Tests

```bash
docker compose -f tools/dev/docker-compose.yml up -d --wait   # optional: a small database for 16 extra tests
make test
```

## Safety design

| Risk | Control |
|---|---|
| Agent changes the platform | The database user can only SELECT, every connection is read-only, and a SQL guard allows one SELECT. No tool can write, deploy or restart. A test fails if agent or tool code could change anything. |
| A fix is applied without a human | Every run ends with a `pending` package. Only a named person can decide, and a decision is only recorded. Suggested commands are text and are never run. |
| A weak or risky plan | Code checks that a plan is complete, warns if the undo step seems to bring back the cause, and blocks fixes when confidence is low. |
| Instructions hidden in logs or commit messages | Tool output is marked as untrusted data, text that reads like an order is flagged, and the agent is told never to obey it. `prompt_injection_in_logs` tests this. |
| Secrets or personal data leak | Tool results are masked before the AI or the trace sees them. |
| Invented evidence | Code rejects any evidence ID that doesn't exist or came from a failed call. |
| Overconfidence | Below 0.5 confidence, or without valid evidence, the result is marked inconclusive and lists what is missing. |
| A real incident dismissed too early | Code refuses a dismissal until the basic checks are done, then challenges it once. It must be tested with a new query, or the result is marked inconclusive. |
| Tuning to known incidents | The agent and prompts contain no incident-specific answers. True causes are kept in `eval/ground_truth/`, which no tool can read. |

**Limitations**

- The checks prove that evidence exists and a plan is complete. They do not prove that either is right, so a person must review every plan.
- Masking works by pattern, so an unlabelled secret or a person's name can get through. The agent does not mask the alert text.
- It can still call a real problem a false alarm, as it did once in the final evaluation, and be just as confident when it is wrong.
- Results come from a simulated platform and a small number of runs. The AI can answer differently each time, because temperature and seed are left at the provider's defaults.
- Reviewers type their own name. There is no login.
- Free Gemini keys have daily and per-minute limits.

## Folder structure

```text
traceroute/
├── platform/      Simulated company, fault injector, settings, health check
├── tools/         Read-only tools, SQL guard, masking
├── agent/         Agent loop, checkers, AI clients
├── prompts/       The four prompts
├── approval/      Approval packages and human decisions
├── dashboard/     The page: try it live, read plans and decide
├── eval/          Scoring and results
├── tests/         Safety and tool tests
├── docs/          Design document and presentation
├── submission/    Real approval packages, reasoning traces, usage declaration
├── alerts/ logs/ traces/ approvals/    Made while running (not committed)
├── CONTRACT.md    Shared formats and rules
└── Makefile       All commands
```

More detail: [`platform`](platform/HANDOFF.md), [`tools`](tools/HANDOFF.md), [`agent`](agent/HANDOFF.md), [`approval`](approval/HANDOFF.md), [`dashboard`](dashboard/HANDOFF.md).

## Usage declaration

The agent uses the Google Gemini API with `gemini-3.5-flash-lite`. The full declaration, with tokens, tool calls, prompt versions, libraries and the AI used to build the project, is in [`submission/USAGE_DECLARATION.md`](submission/USAGE_DECLARATION.md).

## Credits

| Member | Contribution |
|---|---|
| Gokul | Platform, fault injector, integration and submission |
| Raghav | Read-only tools, masking, safety tests and scoring |
| Jai | AI agent, prompts, checkers and recommendations |
| Hrithik | Approval gate, dashboard and live demo; platform design in Level 1 |
