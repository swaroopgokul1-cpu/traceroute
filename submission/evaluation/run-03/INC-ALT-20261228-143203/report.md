# Incident report: INC-ALT-20261228-143203

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | etl_error_count = 3 (baseline 0.003) at 2026-12-28T14:32:03Z |
| Failure class | code_regression |
| Severity | high |
| Affected component | etl |
| Problem began | 2026-12-28T14:30:43Z |

## Root cause

A code regression in ETL commit 378af28 introduced an invalid SQL query missing a GROUP BY clause for e.package_id, causing ETL runs to fail with a syntax error.

## Causal chain

1. A commit (378af28) was deployed to the ETL service at 14:30:24Z, updating the shipment update query. (E7)
2. The updated SQL query referenced column e.package_id without including it in the GROUP BY clause or an aggregate function. (E5, E6)
3. Subsequent ETL runs (starting with run 8643 at 14:30:43Z) failed with a PostgreSQL syntax error: column e.package_id must appear in the GROUP BY clause or be used in an aggregate function. (E5, E6)

## Timeline (UTC)

- **2026-12-28T14:30:24Z** Deploy of ETL commit 378af28 with the simplified query (E7)
- **2026-12-28T14:30:43Z** First ETL run failure (run 8643) due to SQL grouping error (E5)
- **2026-12-28T14:32:03Z** Alerting metric etl_error_count spikes as subsequent runs fail (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A code regression introduced in ETL service commit 378af28 at 14:30:24Z added an invalid SQL query lacking a GROUP BY clause for e.package_id, causing ETL runs starting at 14:30:43Z to fail. | supported | E5, E6, E7 |
| ETL runs are failing due to intermittent database connectivity or lock contention issues. | refuted | none |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Fix the SQL syntax error introduced in ETL commit 378af28 by adding the missing GROUP BY clause for e.package_id, restoring successful ETL runs.

Confidence in this plan: 0.95 (E5, E7, E11)

### Suggested steps

1. **Revert commit 378af28 or fix the SQL query in the ETL service code to correctly include e.package_id in the GROUP BY clause or wrap it in an aggregate function.** (code, etl)

```text
Fix SQL query in ETL service to correct the GROUP BY clause for e.package_id.
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| A further SQL syntax error could prevent the ETL run from succeeding. | low | Review the SQL query syntax carefully before deploying the fix. |

### Impact

- Components: etl, db
- Hubs or packages: 4 failed ETL runs affecting shipment updates \[E11]
- Expected downtime: none, because the fix is applied via a code patch and takes effect on the next scheduled run cycle
- Business impact: ETL pipeline is currently failing every 30 seconds, preventing shipment delivery status updates from being processed.

### How to check that it worked

- Check etl_runs status via run_sql to verify succeeding runs with status 'success' and rows_processed > 0.
- Compare processed shipment delivery updates in shipments table against scan_events to ensure no data is missing or corrupted compared to healthy periods.
- Monitor ETL service logs for 'Run finished' INFO messages instead of ERROR messages.
- Wait for 2 minutes (estimated based on run frequency) to confirm continuous success.

### How to undo it

- If the new code fix fails to compile or run, revert to the previous working commit (1721fdc) as a fallback.

### Alternatives considered

- **Roll back the entire ETL deployment to commit 1721fdc**: Rolling back past the broken commit to 1721fdc would revert previous cleanup changes; reverting or fixing commit 378af28 directly is more targeted.
- **Do nothing and wait for automated redeploy**: The ETL job will continue to fail every 30 seconds until the SQL syntax error in commit 378af28 is corrected.

## Evidence

### E2: get_metric

Arguments:

```text
{"start_ts": "2026-12-28T12:00:00Z", "end_ts": "2026-12-28T14:32:03Z", "name": "etl_error_count"}
```

Result:

```text
[{"ts": "2026-12-28T12:00:00Z", "value": 0}, {"ts": "2026-12-28T12:05:00Z", "value": 0}, {"ts": "2026-12-28T12:10:00Z", "value": 0}, {"ts": "2026-12-28T12:15:00Z", "value": 0}, {"ts": "2026-12-28T12:20:00Z", "value": 0}, {"ts": "2026-12-28T12:25:00Z", "value": 0}, {"ts": "2026-12-28T12:30:00Z", "value": 0}, {"ts": "2026-12-28T12:35:00Z", "value": 0}, {"ts": "2026-12-28T12:40:00Z", "value": 0}, {"ts": "2026-12-28T12:45:00Z", "value": 0}, {"ts": "2026-12-28T12:50:00Z", "value": 0}, {"ts": "2026-12-28T12:55:00Z", "value": 0}, {"ts": "2026-12-28T13:00:00Z", "value": 0}, {"ts": "2026-12-28T13:05:00Z", "value": 0}, {"ts": "2026-12-28T13:10:00Z", "value": 0}, {"ts": "2026-12-28T13:15:00Z", "value": ... (shortened, full version in trace.json)
```

### E5: run_sql

Arguments:

```text
{"query": "SELECT * FROM etl_runs ORDER BY started_ts DESC LIMIT 10;"}
```

Result:

```text
[{"run_id": 8645, "started_ts": "2026-12-28T14:31:43.692057Z", "finished_ts": "2026-12-28T14:31:44.032819Z", "status": "failed", "rows_processed": 0, "error": "column \"e.package_id\" must appear in the GROUP BY clause or be used in an aggregate function"}, {"run_id": 8644, "started_ts": "2026-12-28T14:31:13.690967Z", "finished_ts": "2026-12-28T14:31:13.997087Z", "status": "failed", "rows_processed": 0, "error": "column \"e.package_id\" must appear in the GROUP BY clause or be used in an aggregate function"}, {"run_id": 8643, "started_ts": "2026-12-28T14:30:43.688632Z", "finished_ts": "2026-12-28T14:30:43.984498Z", "status": "failed", "rows_processed": 0, "error": "column \"e.package_id\" mu ... (shortened, full version in trace.json)
```

### E6: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T14:32:03Z", "level": null, "service": "etl", "start_ts": "2026-12-28T14:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T14:00:05Z", "service": "etl", "level": "INFO", "message": "Run finished, 23 shipments updated"}, {"ts": "2026-12-28T14:00:35Z", "service": "etl", "level": "INFO", "message": "Run finished, 17 shipments updated"}, {"ts": "2026-12-28T14:01:05Z", "service": "etl", "level": "INFO", "message": "Run finished, 26 shipments updated"}, {"ts": "2026-12-28T14:01:35Z", "service": "etl", "level": "INFO", "message": "Run finished, 21 shipments updated"}, {"ts": "2026-12-28T14:02:05Z", "service": "etl", "level": "INFO", "message": "Run finished, 24 shipments updated"}, {"ts": "2026-12-28T14:02:35Z", "service": "etl", "level": "INFO", "message": "Run finished, 26 shipments updated"}, {"t ... (shortened, full version in trace.json)
```

### E7: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-28T00:00:00Z", "end_ts": "2026-12-28T14:32:03Z"}
```

Result:

```text
[{"ts": "2026-12-28T05:07:16Z", "service": "generator", "commit": "6f6ec8a", "author": "Meera K", "message": "Update hub display names", "config_change": null}, {"ts": "2026-12-28T11:07:22Z", "service": "etl", "commit": "1721fdc", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-28T14:30:24Z", "service": "etl", "commit": "378af28", "author": "Dev P", "message": "Simplify shipment update query", "config_change": null}]
```

### E8: read_config

Arguments:

```text
{"service": "etl"}
```

Result:

```text
{"service": "etl", "description": "Turns scans into expected and actual delivery times", "run_every_seconds": 30, "lock_timeout_seconds": 5, "eta_minutes_after_out_for_delivery": 40, "timezone": "UTC", "database": {"host": "db", "port": 5432, "name": "traceroute", "user": "etl_app", "password": "[MASKED_SECRET]"}, "carrier_api": {"base_url": "http://carrier_api:8080", "timeout_ms": 2000, "retries": 2, "parcels_per_request": 5, "api_key": "[MASKED_SECRET]"}}
```

### E9: get_service_health

Arguments:

```text
{"start_ts": "2026-12-28T14:00:00Z", "service": "ingestion", "end_ts": "2026-12-28T14:32:03Z"}
```

Result:

```text
{"error_rate": 0.0095, "last_success_ts": "2026-12-28T14:32:02.976343Z", "latency_ms": 3385.2}
```

### E10: get_service_health

Arguments:

```text
{"start_ts": "2026-12-28T14:00:00Z", "service": "carrier_api", "end_ts": "2026-12-28T14:32:03Z"}
```

Result:

```text
{"error_rate": 0.0, "last_success_ts": "2026-12-28T14:31:43Z", "latency_ms": 85.3}
```

### E11: run_sql

Arguments:

```text
{"query": "SELECT count(*) FROM etl_runs WHERE started_ts >= '2026-12-28T14:30:43Z' AND status = 'failed';"}
```

Result:

```text
[{"count": 4}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 11 data tool calls, 12 AI calls
- Tokens: 190440 in, 4109 out
- Time: 22.88 s
- Ended because: recommendation submitted
