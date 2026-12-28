# Tools, tests and evaluation handoff (Raghav)

The read-only tools the agent uses to investigate, the tests that prove they are safe, and the scoring of the agent. Follows CONTRACT.md v2.0.

## What was built in Level 2

| What | Where |
|---|---|
| Four new tools: `search_past_incidents`, `read_config`, `get_dependency_map`, `get_service_health` | `tools/platform_files_tool.py`, `tools/health_tool.py` |
| Stronger masking: 12-digit IDs, more secret names, more phone formats | `tools/masking.py` |
| A warning flag on evidence that tries to give orders to the AI | `tools/suspicious.py` |
| A safety test that fails if `tools/` or `agent/` could change anything | `tests/safety_scan.py`, `tests/watch_writes.py` |
| Scoring on random incidents, with a report | `eval/run_eval.py` |

Good for the live demo. None of these needs Docker or an AI key:

```
python -m tools.mask_demo          # secrets before and after masking
python -m tools.suspicious_demo    # which texts are flagged
python -m tests.safety_scan        # proof that the code is read-only
python -m eval.run_eval --sample   # the report, with fake numbers
```

## Run the tests

From the repo root. You need Python 3.11 and Docker. On Windows, use `.venv\Scripts\python` for `python`.

```
pip install -r requirements.txt
docker compose -f tools/dev/docker-compose.yml up -d --wait
python -m pytest tools tests
```

- Expected: everything passes and nothing is skipped. Skipped tests mean the test database is not running.
- The test database uses port 5434, so it can run beside the real platform on 5433.
- Tests and the demo use `tools/dev/dev.env` (fake values), never your `.env`.

```
python -m tools.demo                                          # see every tool work on sample data
python check_contract.py b                                    # check against the contract
docker compose -f tools/dev/docker-compose.yml down -v        # stop and wipe the test database
```

## Connect to the real platform

1. Copy `.env.example` to `.env` and start the platform.
2. Run `python -m tools.check_db`. It must print `OK: can read all 3 tables, cannot write`.

The reader has these rights, and must have no others:

```sql
GRANT USAGE ON SCHEMA public TO agent_reader;
GRANT SELECT ON scan_events, shipments, etl_runs TO agent_reader;
```

`LOGS_DIR`, `DEPLOYS_PATH` and `PLATFORM_DIR` are optional settings. The defaults are `logs`, `platform/deploys.json` and `platform`.

## Use it from the agent

```python
from tools import call_tool, reset_evidence

reset_evidence()        # once per incident
record = call_tool("run_sql", {"query": "SELECT count(*) FROM shipments"})
# {"evidence_id": "E1", "tool": "run_sql", "args": {...}, "result": [{"count": 360}]}
```

- If the result contains text that reads like an order to the AI, the record also has `"suspicious_content": true`. Otherwise that key is left out.
- `call_tool` never raises. On failure, `result` is `{"error": "<reason>"}`.
- Failed calls also get an evidence ID. The verifier should not accept a refused request (such as blocked SQL) as support for a claim.

## Functions

| Function | File | Does |
|---|---|---|
| `call_tool(name, args)` | registry.py | Runs a tool, masks, numbers and stores the result |
| `reset_evidence()` | registry.py | Restarts the IDs at E1 |
| `get_evidence(evidence_id)` | registry.py | Looks up an earlier result, or None |
| `get_schemas(provider)` | registry.py | Tool definitions for generic, gemini, anthropic or openai |
| `run_sql(query)` | sql_tool.py | One SELECT, at most 200 rows, 5 s limit |
| `read_logs(service, start_ts, end_ts, level=None)` | logs_tool.py | Log lines, oldest first, at most 200 |
| `get_metric(name, start_ts, end_ts)` | metrics_tool.py | `{ts, value}` per complete 5-minute bucket |
| `get_deploy_history(start_ts, end_ts)` | deploys_tool.py | Deploys, oldest first |
| `search_past_incidents(query, limit=5)` | platform_files_tool.py | Past incidents that share words with the query, best first |
| `read_config(service)` | platform_files_tool.py | One service's current settings |
| `get_dependency_map(service=None)` | platform_files_tool.py | What each service depends on |
| `get_service_health(service, start_ts, end_ts)` | health_tool.py | `{error_rate, last_success_ts, latency_ms}` |
| `is_suspicious(value)` | suspicious.py | True if any text reads like an order to the AI |
| `check_sql(query)`, `guard_sql(query)` | sql_guard.py | Check a query; check it and add the row limit |
| `mask(value)` | masking.py | Mask text, lists or dicts |

## Details the contract leaves open

- Buckets still in progress are left out, because they would look like a drop.
- Empty buckets are 0 for counts and null for `on_time_rate` and `ingestion_lag_seconds`.
- If results are cut at 200 or lines are unreadable, the last item is `{"_notice": "..."}`. It is not data.
- Connection strings keep the host, because it helps diagnosis. The username and password are masked.

## What `get_service_health` measures

| Service | `error_rate` | `latency_ms` |
|---|---|---|
| etl | Runs that failed or could not start | Average run time |
| ingestion | Quarantined scans and logged errors. About 0.01 is normal | 95th percentile delay |
| carrier_api | Refused requests | Average answer time |
| generator | Share of log lines that are errors | null |
| db | null, because it has no log | null |

- `null` means there was nothing to measure. It does not mean healthy.
- `last_success_ts` can be earlier than `start_ts`: it says when the service last worked.

## Read-only: four layers

1. `sql_guard.py` allows one SELECT, with no comments or risky functions.
2. The `agent_reader` role has SELECT and nothing else.
3. Every connection is a read-only transaction.
4. Prepared execution makes PostgreSQL refuse several statements in one call.

`tests/test_safety_scan.py` checks this in two ways. It reads the code in `tools/` and `agent/` for anything that could write files, run commands, change data or open the true answers. Then it really runs every tool, and the agent with a fake AI, and fails if anything is written outside `traces/` and `approvals/`. If new code needs an exception, add it to `EXCEPTIONS` in `tests/safety_scan.py` with a reason.

## Score the agent

Needs Docker and an AI key in `.env`. **It resets the platform.** Allow about 8 minutes and up to 12 AI calls for each incident.

```
python -m eval.run_eval --runs 3                 # 3 secret random incidents
python -m eval.run_eval --all                    # every kind of fault once
python -m eval.run_eval --faults schema_change   # only the ones you name
```

- The report is `eval/results.md`. Runs are added to it. Use `--fresh` to start a new list.
- The true answer is opened only after the agent has finished. Runs that do not finish count as wrong.
- `--sample` writes invented numbers to `traces/eval_sample.md`. Never present those as real.
- Level 1 scores are in `eval/results_level1.md`. `eval.run` and `eval.live` still write there.

## Latest scores

The final agent ran once on each of the 12 kinds of fault: 11 detected, 9 fully right. See `eval/results.md`, with the traces in `submission/evaluation/`. Two runs with an earlier agent are in `eval/results_earlier_agent.md`.

## Known issues

- `scan_volume` goes by `event_ts`, so during an ingestion delay recent buckets look low until late scans arrive. Compare it with `ingestion_lag_seconds`.
- `etl_error_count` ignores runs stuck in `running`. Check `etl_runs` with `run_sql`.
- All SQL comments are blocked, even harmless ones, as are `pg_*` functions and catalogs. The error says what to change.
- Masking works by pattern. A secret with no label and no known format, and people's names, are not caught.
- A separate 10-digit number starting with 6 to 9 is masked as an Indian phone number. `PKG9876543210` is safe; a bare 10-digit package ID is not.
- Text after `token:` or `password:` is masked even if harmless, such as `invalid token: expired`.
- Any separate 12-digit number is masked as an ID, even if it is only a count.
- The suspicious text check looks for known kinds of phrases in English. A cleverly worded order can get past it, so the read-only layers matter more.
- `carrier_api` health is read from the wording of its once-a-minute log line. If that wording changes, update `_SUMMARY` in `tools/health_tool.py`.
