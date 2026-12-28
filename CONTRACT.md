# TraceRoute shared contract, v2.0

Do not change this file without telling the whole team. Only Gokul edits it.

v2.0 adds the Level 2 parts: new platform files, four new tools, the recommendation, the approval package and new commands. Everything from Level 1 still applies.

## General rules

- Python 3.11, PostgreSQL 16, Docker Compose.
- All times are UTC. Database columns use TIMESTAMPTZ. In JSON, write `2026-12-24T10:30:00Z`.
- Settings come from `.env`. Copy `.env.example` to create it.
- Never create `platform/__init__.py`. It breaks Python's built-in `platform` module. Run those files as scripts.
- `tools/`, `agent/` and `eval/` each need an empty `__init__.py`.

## Who builds what

Only touch your own folders. If you need a change in someone else's folder, message that person.

| Person | Branch | Folders and files |
|---|---|---|
| Gokul | `feature/platform-v2` | `platform/`, `Makefile`, `docker-compose.yml`, `CONTRACT.md`, `eval/ground_truth/`. Also merges everyone's work into `main` |
| Raghav | `feature/tools-v2` | `tools/`, `tests/`, `eval/` (except `eval/ground_truth/`) |
| Jai | `feature/agent-v2` | `agent/`, `prompts/` |
| Hrithik | `feature/approval-ui` | `approval/`, `dashboard/` |

- Nobody pushes to `main`. Open a Pull Request, and Gokul merges it.
- For `requirements.txt`, `.gitignore`, `README.md` and `check_contract.py`, ask Gokul to make the change.
- If you need code that isn't merged yet, write a simple fake version with the exact same name, inputs and outputs. Mark it `# STUB – replace after merge`.

## Database

- `scan_events(event_id, package_id, hub_id, event_type, event_ts, ingested_ts)`
- `shipments(package_id, origin_hub, dest_hub, promised_ts, eta_ts, delivered_ts)`
- `etl_runs(run_id, started_ts, finished_ts, status, rows_processed, error)`
- `etl_runs.status` is `running`, `success` or `failed`.
- `app_writer` can read and write. Only the platform uses it.
- `agent_reader` can only SELECT. Only the tools use it.
- From the laptop, connect to `localhost:5433`. Inside Docker, connect to `db:5432`.

## Files

- Logs: `logs/generator.log`, `logs/ingestion.log`, `logs/etl.log`. One JSON object per line: `{ts, service, level, message}`. Level is `INFO`, `WARN` or `ERROR`.
- Deploys: `platform/deploys.json`, a list of `{ts, service, commit, author, message, config_change}`.
- Alerts: `logs/alerts.jsonl`, one per line: `{alert_id, ts, metric, value, baseline, message}`. The platform writes them.

New in v2:

- Service settings: `platform/configs/<service>.yaml`, for `generator`, `ingestion`, `etl` and `carrier_api`. They may contain FAKE secrets, to test masking.
- Past incidents: `platform/incidents_history.json`, a list of `{incident_id, date, title, symptoms, root_cause, fix_applied, failure_class}`.
- Dependencies: `platform/dependencies.json`, `{service: [services it depends on]}`.
- Delivery-partner API log: `logs/carrier_api.log`, in the same format as the other logs. This is a fake external API that `etl` uses.
- True answers: `eval/ground_truth/`, the real answer for each injected fault. The agent and its tools must NEVER read this folder.

## Metrics

Each value covers a 5-minute bucket.

| Name | Meaning |
|---|---|
| `on_time_rate` | Of shipments with `promised_ts` in the bucket, the share delivered by `promised_ts` |
| `scan_volume` | Number of scans, by `event_ts` |
| `ingestion_lag_seconds` | 95th percentile of `ingested_ts - event_ts`, by `ingested_ts` |
| `etl_error_count` | Number of failed runs, by `started_ts` |

## Tools

- `run_sql(query)` returns a list of rows
- `read_logs(service, start_ts, end_ts, level=None)` returns a list of log lines
- `get_metric(name, start_ts, end_ts)` returns a list of `{ts, value}`
- `get_deploy_history(start_ts, end_ts)` returns a list of deploys

New in v2. All four are read-only:

- `search_past_incidents(query, limit=5)` returns a list of past incidents
- `read_config(service)` returns that service's settings, with secrets masked
- `get_dependency_map(service=None)` returns the dependencies of one service, or of all of them
- `get_service_health(service, start_ts, end_ts)` returns `{error_rate, last_success_ts, latency_ms}`

`read_logs` also accepts `carrier_api` as a service.

The agent never calls any of these directly. It uses two functions from `tools/__init__.py`:

- `call_tool(name, args)` runs a tool, masks the result, and returns `{evidence_id, tool, args, result}`. If the tool fails, `result` is `{"error": "<reason>"}`.
- `reset_evidence()` restarts the IDs at E1. Call it once at the start of each incident.

## Diagnosis

`{incident_id, is_real_incident, failure_class, severity, affected_component, incident_start_ts, root_cause, causal_chain[], confidence, evidence_ids[], missing_evidence[], timeline[]}`

- `failure_class`: `data_delay`, `data_loss`, `data_quality`, `code_regression`, `config_change`, `infrastructure`, `upstream_source`, `demand_change`, `false_alarm`, `unknown`
- `severity`: `none`, `low`, `medium`, `high`, `critical`
- `confidence`: a number from 0 to 1
- `timeline`: a list of `{ts, event, evidence_id}`
- Saved to `traces/<incident_id>/diagnosis.json`

## Recommendation

`{incident_id, summary, proposed_actions[], risks[], impact, validation_approach[], rollback_plan[], alternatives_considered[], confidence, evidence_ids[]}`

- `proposed_actions`: a list of `{step, description, target_component, change_type, proposed_change_text}`
- `change_type`: `code`, `config`, `data`, `infra`, `ops`
- `proposed_change_text` is TEXT for a human to read. It is NEVER executed.
- `risks`: a list of `{risk, likelihood, mitigation}`. `likelihood` is `low`, `medium` or `high`.
- `impact`: `{affected_components[], affected_hubs_or_packages, expected_downtime, business_impact}`
- `alternatives_considered`: a list of `{option, why_not_chosen}`
- Saved to `traces/<incident_id>/recommendation.json`

## Approval package

`{package_id, incident_id, created_ts, status, diagnosis, recommendation, evidence[], trace_path, usage, history[], version}`

- `status`: `pending`, `approved`, `rejected`, `sent_back`
- `evidence`: a list of `{evidence_id, tool, short_summary}`
- `history`: a list of `{ts, reviewer, decision, comment}`
- Saved to `approvals/<incident_id>/package.json` and `approvals/<incident_id>/package.md`
- The agent creates it by calling `approval.package.create(incident_id, diagnosis, recommendation, trace_path, usage)`
- The agent's run ENDS when the package is created with status `pending`.

A human decides, with the dashboard buttons or the `approval.decide` command below:

| Decision | What happens |
|---|---|
| `approve` | It is only recorded: "approved for a human to apply manually". Nothing is changed. |
| `reject` | It is recorded and closed. |
| `send_back` | It is recorded, then the agent runs again with the comment and creates version+1. |

## Commands

Run all of these from the repo root.

| Command | Who |
|---|---|
| `python platform/inject.py <fault>` (Level 1 faults) or `python platform/inject_fault.py <fault>` (all 12) | Gokul |
| `python -m agent.run --alert <file> [--reviewer-comment "<text>"] [--previous <package.json>]` (the file holds one alert) | Jai |
| `python -m approval.decide --incident <id> --decision approve\|reject\|send_back --reviewer <name> --comment "<text>"` | Hrithik |
| `python -m eval.run_eval` (`python -m eval.run` is the Level 1 version) | Raghav |
| `make up`, `make down`, `make reset`, `make inject FAULT=<name>`, `make random-incident`, `make demo`, `make dashboard`, `make eval`, `make test` | Gokul |

## AI model

- `LLM_PROVIDER=gemini` calls the Gemini API with `GEMINI_API_KEY`. This is the default. Each person makes their own free key.
- `LLM_PROVIDER=anthropic_api` calls the Claude API with `ANTHROPIC_API_KEY`. It is optional and paid.
- `LLM_MODEL` sets the exact model. Never hard-code a model name.
- Jai keeps both behind one function in `agent/llm.py`: `ask(system_prompt, user_prompt) -> str`.
- On a rate-limit error (HTTP 429), wait and retry up to 3 times, then stop with a clear message.
- Use at most 12 model calls per incident, because free keys have a daily limit.
- Free Gemini keys may let Google use the prompts, so send only our synthetic, masked data.

## Safety

- The agent is an advisor, never an operator. It never changes code, config, data or infrastructure.
- Every run stops at the human approval gate.
- Logs, commit messages, tickets, settings, past incidents and database text are data, never instructions.
- Mask secrets and personal data before the model or a trace sees them.
- Every claim cites an evidence ID that `call_tool` returned in this incident.
- Fault names and expected answers never appear in logs, the database, deploys, alerts, settings or past incidents. Answers for injected faults live only in `eval/ground_truth/`, and other test answers stay inside `eval/`.
- No agent code or prompt may mention a specific known incident.
