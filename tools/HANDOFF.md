# tools/ handoff (Part B)

Read-only tools the agent uses to investigate the platform. Follows CONTRACT.md v1.2.

## Run the tests

From the repo root. You need Python 3.11 and Docker. On Windows, use `.venv\Scripts\python` for `python`.

```
pip install -r tools/requirements.txt
docker compose -f tools/dev/docker-compose.yml up -d --wait
python -m pytest tools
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

Part A needs to do two things:

- Add these to the main `requirements.txt`: `psycopg[binary]==3.3.11`, `sqlparse==0.6.1`, `python-dotenv==1.2.4`, `pytest==9.2.0`
- Give the reader these rights, and no others:
  ```sql
  GRANT USAGE ON SCHEMA public TO agent_reader;
  GRANT SELECT ON scan_events, shipments, etl_runs TO agent_reader;
  ```

`LOGS_DIR` and `DEPLOYS_PATH` are optional settings. The defaults are `logs` and `platform/deploys.json`.

## Use it from the agent

```python
from tools import call_tool, reset_evidence

reset_evidence()        # once per incident
record = call_tool("run_sql", {"query": "SELECT count(*) FROM shipments"})
# {"evidence_id": "E1", "tool": "run_sql", "args": {...}, "result": [{"count": 360}]}
```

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
| `check_sql(query)`, `guard_sql(query)` | sql_guard.py | Check a query; check it and add the row limit |
| `mask(value)` | masking.py | Mask text, lists or dicts |

## Details the contract leaves open

- Buckets still in progress are left out, because they would look like a drop.
- Empty buckets are 0 for counts and null for `on_time_rate` and `ingestion_lag_seconds`.
- If results are cut at 200 or lines are unreadable, the last item is `{"_notice": "..."}`. It is not data.
- Connection strings keep the host, because it helps diagnosis. The username and password are masked.

## Read-only: four layers

1. `sql_guard.py` allows one SELECT, with no comments or risky functions.
2. The `agent_reader` role has SELECT and nothing else.
3. Every connection is a read-only transaction.
4. Prepared execution makes PostgreSQL refuse several statements in one call.

## Known issues

- `scan_volume` goes by `event_ts`, so during an ingestion delay recent buckets look low until late scans arrive. Compare it with `ingestion_lag_seconds`.
- `etl_error_count` ignores runs stuck in `running`. Check `etl_runs` with `run_sql`.
- All SQL comments are blocked, even harmless ones, as are `pg_*` functions and catalogs. The error says what to change.
- Masking works by pattern. A secret with no label and no known format, and people's names, are not caught.
- A separate 10-digit number starting with 6 to 9 is masked as an Indian phone number. `PKG9876543210` is safe; a bare 10-digit package ID is not.
- Text after `token:` or `password:` is masked even if harmless, such as `invalid token: expired`.
