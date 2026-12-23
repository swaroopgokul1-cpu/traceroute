# TraceRoute

**An AI agent that traces a bad signal back to its root cause, read-only and with evidence for every claim.**

IITM FedEx SMART Center Hackathon, Shaastra 2027, Level 1

- Demo: TODO link
- Presentation: TODO link

<!-- Before submitting: search this file for TODO and clear every one. Delete any claim the code does not back up. -->

## Overview

When a data platform misbehaves, the alert says *that* a number moved, not *why*. TraceRoute takes an abnormal signal from a live package-tracking platform and works out what went wrong, where and why.

1. **Observe and detect:** is it a real incident or a false alarm? What class of failure, and how severe?
2. **Investigate:** form competing hypotheses, gather evidence for and against each, and build a timeline.
3. **Diagnose:** name the root cause, with a confidence level and the evidence behind it. If the evidence is weak, say so and list what is missing.

The agent has no list of known incidents. It works only from what its tools return, so it can be pointed at faults it has not seen before.

### Example result

TODO: paste one real diagnosis from `traces/`.

## Architecture

```mermaid
flowchart LR
    INJ[Fault injector] --> PLAT
    subgraph PLAT[Simulated logistics platform]
        GEN[generator] --> ING[ingestion] --> DB[(PostgreSQL 16)]
        DB <--> ETL[etl]
    end
    PLAT --> SRC[Database, logs, deploy history]
    SRC -->|read-only| TOOLS[Tools]
    TOOLS --> FILTER[Safety filter: mask and wrap]
    FILTER -->|evidence E1, E2, ...| AGENT[Agent loop]
    ALERT[Alert] --> AGENT
    AGENT --> OUT[Diagnosis JSON and trace]
```

**Agent loop:** Observe → Detect → Hypothesise → Investigate → Diagnose → Verify

| Stage | What it does |
|---|---|
| Observe | Reads the alert and pulls the surrounding metrics |
| Detect | Decides real incident or false alarm, failure class and severity |
| Hypothesise | Lists competing explanations and what would confirm or rule out each |
| Investigate | Calls tools to test the hypotheses and builds the timeline |
| Diagnose | Picks the best-supported cause and sets a confidence level |
| Verify | Checks that every cited evidence ID was actually retrieved and supports the claim |

### Tools

All tools are read-only.

| Tool | Returns |
|---|---|
| `run_sql(query)` | Rows from the platform database |
| `read_logs(service, start_ts, end_ts, level=None)` | Log lines from `generator`, `ingestion` or `etl` |
| `get_metric(name, start_ts, end_ts)` | Values for `on_time_rate`, `scan_volume`, `ingestion_lag_seconds` or `etl_error_count` |
| `get_deploy_history(start_ts, end_ts)` | Deploys and config changes |

Each result is masked, then wrapped as `{evidence_id, tool, args, result}`.

### Diagnosis format

| Field | Meaning |
|---|---|
| `incident_id` | ID of this investigation |
| `is_real_incident` | `false` for a false alarm |
| `failure_class`, `severity` | What kind of failure, and how bad |
| `affected_component` | Where it went wrong |
| `incident_start_ts` | When it began, which may be before the alert |
| `root_cause`, `causal_chain` | Why it happened, step by step |
| `confidence` | 0 to 1 |
| `evidence_ids` | Evidence supporting the diagnosis |
| `missing_evidence` | What would raise confidence |
| `timeline` | Ordered events |

## Setup

**You need:** Docker with Compose v2, `make`, Git, and an API key for TODO provider. On Windows, use WSL 2.

```bash
git clone https://github.com/TODO-OWNER/traceroute.git
cd traceroute
cp .env.example .env    # then add your API key
make up
make demo
```

| Command | What it does |
|---|---|
| `make up` | Builds and starts the database and platform services |
| `make demo` | Injects a fault, raises an alert, runs the agent and prints the diagnosis |
| `make inject FAULT=<name>` | Injects one fault |
| `make eval` | Runs every evaluation scenario and prints scores |
| `make down` | Stops everything |

Never commit `.env`. It is in `.gitignore`.

## Injecting a fault

With the platform running:

```bash
make inject FAULT=<name>
```

| Fault | What breaks | What you should see |
|---|---|---|
| TODO | TODO | TODO |

To run the agent on the resulting alert:

```bash
TODO: agent command
```

The injector's fault names are never written to the logs, the database or the deploy history, so the agent cannot read the answer.

**To test your own incident:** TODO: how judges add a new fault, or point the agent at their own alert file.

## Running eval

```bash
make eval
```

Eval injects each scenario, runs the agent, and compares its diagnosis with the known answer. The agent never sees that answer. False alarms are included.

| Metric | Question it answers | Result |
|---|---|---|
| Detection accuracy | Were real incidents and false alarms told apart? | TODO |
| Failure class accuracy | Was the class right? | TODO |
| Root cause accuracy | Was the cause right? | TODO |
| Evidence validity | Does every cited ID exist in the trace? | TODO |
| Time per incident | How long did a diagnosis take? | TODO |

Scenarios: TODO count. Runs per scenario: TODO. Date: TODO.

**Known failures:** TODO: list what the agent got wrong and why.

## Safety design

| Risk | Control |
|---|---|
| Agent changes the platform | Tools connect as `agent_reader`, which has `SELECT` only. No tool can write, deploy or restart anything. |
| Instructions hidden in logs or commit messages | Retrieved text is treated as data. It is wrapped as evidence and never followed as an instruction. |
| Secrets or personal data leak | Every tool result is masked before it reaches the model or a trace. |
| Invented evidence | The Verify stage rejects any evidence ID that no tool call returned. |
| Overconfident diagnosis | Weak evidence lowers confidence, and the gaps are listed in `missing_evidence`. |
| Tuning to known incidents | Prompts and agent code contain no incident-specific answers. Expected answers live only in `eval/`, out of the agent's reach. |

Every investigation is saved in `traces/` so it can be audited step by step.

**Limitations:** TODO: be specific, for example what the masking does not catch.

## Folder structure

```text
traceroute/
├── platform/      Simulated platform, fault injector, deploys.json
├── tools/         Read-only tools and safety filter
├── agent/         Agent loop
├── prompts/       Versioned prompts, one file per stage
├── eval/          Scenarios, expected answers and scoring
├── traces/        Saved investigations (not committed)
├── logs/          Platform logs as JSON lines (not committed)
├── .env.example   Settings template
└── README.md
```

<!-- Do not add platform/__init__.py: it would shadow Python's built-in "platform" module. Run files as scripts instead. -->

## Usage declaration

### AI inside TraceRoute

| Item | Value |
|---|---|
| Provider | TODO |
| Model and exact version | TODO |
| Temperature and other settings | TODO |
| Prompts | [`prompts/`](prompts/), version TODO |

### AI used to build TraceRoute

| Tool | Used for |
|---|---|
| Claude (Claude Opus 5.6) | README and repository setup, TODO anything else |
| TODO | TODO |

The team reviewed and tested all AI-generated code. <!-- TODO: keep only if true -->

### Data and libraries

All shipment data is synthetic. No real customer or FedEx data is used.

| Library | Version | Licence |
|---|---|---|
| Python | 3.11 | PSF |
| PostgreSQL | 16 | PostgreSQL |
| TODO | TODO | TODO |

## Level 2 plan

TODO: check these against the Level 2 brief.

1. **Suggest fixes:** propose a remedy for each diagnosis, with its risk and how to undo it. A person approves before anything runs.
2. **Broader sources:** add connectors for tools teams already use, behind the same read-only interface.
3. **Learn from past incidents:** retrieve similar earlier cases as leads to check, never as evidence.
4. **Harder tests:** overlapping faults, missing logs and misleading deploys.

## Credits

Built by team TODO for the IITM FedEx SMART Center Hackathon, Shaastra 2027.

| Member | Contribution |
|---|---|
| Gokul | Integration and submission |
| Hrithick | TODO |
| Jai | TODO |
| Raghav | TODO |
