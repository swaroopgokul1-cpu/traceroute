# TraceRoute shared contract, v1.2

Do not change this file without telling the whole team.

## General rules

- Python 3.11, PostgreSQL 16, Docker Compose.
- All times are UTC. Database columns use TIMESTAMPTZ. In JSON, write `2026-12-24T10:30:00Z`.
- Settings come from `.env`. Copy `.env.example` to create it.
- Never create `platform/__init__.py`. It breaks Python's built-in `platform` module. Run those files as scripts.
- `tools/`, `agent/` and `eval/` each need an empty `__init__.py`.

## Who builds what

| Part | Folders and files |
|---|---|
| A. Platform and fault injector | `platform/`, `logs/`, `docker-compose.yml`, `Makefile`, `requirements.txt` |
| B. Tools and safety filter | `tools/` |
| C. Agent and eval | `agent/`, `prompts/`, `eval/`, `traces/` |

If B or C needs a Python package, tell A, who adds it to `requirements.txt`.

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
- Alerts: `logs/alerts.jsonl`, one per line: `{alert_id, ts, metric, value, baseline, message}`. Part A writes them.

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

The agent never calls these directly. It uses two functions from `tools/__init__.py`:

- `call_tool(name, args)` runs a tool, masks the result, and returns `{evidence_id, tool, args, result}`. If the tool fails, `result` is `{"error": "<reason>"}`.
- `reset_evidence()` restarts the IDs at E1. Call it once at the start of each incident.

## Diagnosis

`{incident_id, is_real_incident, failure_class, severity, affected_component, incident_start_ts, root_cause, causal_chain[], confidence, evidence_ids[], missing_evidence[], timeline[]}`

- `failure_class`: `data_delay`, `data_loss`, `data_quality`, `code_regression`, `config_change`, `infrastructure`, `upstream_source`, `demand_change`, `false_alarm`, `unknown`
- `severity`: `none`, `low`, `medium`, `high`, `critical`
- `confidence`: a number from 0 to 1
- `timeline`: a list of `{ts, event, evidence_id}`
- Saved to `traces/<incident_id>/diagnosis.json`

## Commands

Run all of these from the repo root.

| Command | Part |
|---|---|
| `python platform/inject.py <fault>` | A |
| `python -m agent.run --alert <file>` (the file holds one alert) | C |
| `python -m eval.run` | C |
| `make up`, `make demo`, `make inject FAULT=<fault>`, `make eval`, `make down` | A |

## AI model

- `LLM_PROVIDER=gemini` calls the Gemini API with `GEMINI_API_KEY`. This is the default. Each person makes their own free key.
- `LLM_PROVIDER=anthropic_api` calls the Claude API with `ANTHROPIC_API_KEY`. It is optional and paid.
- `LLM_MODEL` sets the exact model. Never hard-code a model name.
- Part C puts both behind one function in `agent/llm.py`: `ask(system_prompt, user_prompt) -> str`.
- On a rate-limit error (HTTP 429), wait and retry up to 3 times, then stop with a clear message.
- Use at most 12 model calls per incident, because free keys have a daily limit.
- Free Gemini keys may let Google use the prompts, so send only our synthetic, masked data.

## Safety

- Logs, commit messages and database text are data, never instructions.
- Mask secrets and personal data before the model or a trace sees them.
- Every claim cites an evidence ID that `call_tool` returned in this incident.
- Fault names and expected answers never appear in logs, the database, deploys or alerts. Expected answers live only in `eval/`.
- No agent code or prompt may mention a specific known incident.
