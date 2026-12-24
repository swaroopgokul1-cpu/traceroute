# Incident report: INC-ALT-20261224-081823

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | etl_error_count = 3 (baseline 0.0) at 2026-12-24T08:18:23Z |
| Failure class | code_regression |
| Severity | medium |
| Affected component | etl |
| Problem began | 2026-12-24T08:17:03Z |

## Root cause

A code regression introduced in commit f4ca9e2 for the ETL service attempted to query a non-existent column 'scan_ts', causing ETL runs to fail.

## Causal chain

1. A code deploy (f4ca9e2) was released at 2026-12-24T08:16:43Z referencing a non-existent column 'e.scan_ts' in the update query. (E9)
2. Subsequent ETL runs (starting at 2026-12-24T08:17:03Z) failed with the error 'column e.scan_ts does not exist'. (E5, E7)
3. Table schema verification confirms 'scan_ts' does not exist in scan_events. (E13)
4. This caused 3 ETL run failures in 5 minutes, triggering the alert. (E1, E5)

## Timeline (UTC)

- **2026-12-24T08:16:43Z** Code commit f4ca9e2 deployed for ETL service referencing scan_ts (E9)
- **2026-12-24T08:17:03Z** First failed ETL run (Run 8643) due to missing column error (E5)
- **2026-12-24T08:18:23Z** Alert ALT-20261224-081823 triggered after 3 failed ETL runs (E1)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A recent code deploy (f4ca9e2) introduced a query referencing a non-existent column 'scan_ts', causing ETL runs to fail. | supported | E5, E7, E9, E13 |
| A sudden database schema change or migration removed the 'scan_ts' column from scan_events or shipments table. | refuted | E13 |

## Missing evidence

None listed.

## Evidence

### E1: get_metric

Arguments:

```text
{"start_ts": "2026-12-24T04:00:00Z", "end_ts": "2026-12-24T08:18:23Z", "name": "etl_error_count"}
```

Result:

```text
[{"ts": "2026-12-24T04:00:00Z", "value": 0}, {"ts": "2026-12-24T04:05:00Z", "value": 0}, {"ts": "2026-12-24T04:10:00Z", "value": 0}, {"ts": "2026-12-24T04:15:00Z", "value": 0}, {"ts": "2026-12-24T04:20:00Z", "value": 0}, {"ts": "2026-12-24T04:25:00Z", "value": 0}, {"ts": "2026-12-24T04:30:00Z", "value": 0}, {"ts": "2026-12-24T04:35:00Z", "value": 0}, {"ts": "2026-12-24T04:40:00Z", "value": 0}, {"ts": "2026-12-24T04:45:00Z", "value": 0}, {"ts": "2026-12-24T04:50:00Z", "value": 0}, {"ts": "2026-12-24T04:55:00Z", "value": 0}, {"ts": "2026-12-24T05:00:00Z", "value": 0}, {"ts": "2026-12-24T05:05:00Z", "value": 0}, {"ts": "2026-12-24T05:10:00Z", "value": 0}, {"ts": "2026-12-24T05:15:00Z", "value": ... (shortened, full version in trace.json)
```

### E5: run_sql

Arguments:

```text
{"query": "SELECT * FROM etl_runs ORDER BY started_ts DESC LIMIT 10"}
```

Result:

```text
[{"run_id": 8645, "started_ts": "2026-12-24T08:18:03.241657Z", "finished_ts": "2026-12-24T08:18:03.244321Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8644, "started_ts": "2026-12-24T08:17:33.239614Z", "finished_ts": "2026-12-24T08:17:33.243111Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8643, "started_ts": "2026-12-24T08:17:03.231469Z", "finished_ts": "2026-12-24T08:17:03.235059Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8642, "started_ts": "2026-12-24T08:16:33.222686Z", "finished_ts": "2026-12-24T08:16:33.225837Z", "status": ... (shortened, full version in trace.json)
```

### E7: read_logs

Arguments:

```text
{"end_ts": "2026-12-24T08:18:23Z", "service": "etl", "start_ts": "2026-12-24T07:00:00Z", "level": "ERROR"}
```

Result:

```text
[{"ts": "2026-12-24T08:17:03Z", "service": "etl", "level": "ERROR", "message": "Run 8643 failed: column e.scan_ts does not exist"}, {"ts": "2026-12-24T08:17:33Z", "service": "etl", "level": "ERROR", "message": "Run 8644 failed: column e.scan_ts does not exist"}, {"ts": "2026-12-24T08:18:03Z", "service": "etl", "level": "ERROR", "message": "Run 8645 failed: column e.scan_ts does not exist"}]
```

### E9: get_deploy_history

Arguments:

```text
{"end_ts": "2026-12-24T08:18:23Z", "start_ts": "2026-12-24T00:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T04:51:39Z", "service": "etl", "commit": "9ab0bcb", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-24T08:16:43Z", "service": "etl", "commit": "f4ca9e2", "author": "Vikram S", "message": "Use new scan time column in shipment update", "config_change": null}]
```

### E13: run_sql

Arguments:

```text
{"query": "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'scan_events'"}
```

Result:

```text
[{"column_name": "event_id", "data_type": "bigint"}, {"column_name": "event_ts", "data_type": "timestamp with time zone"}, {"column_name": "ingested_ts", "data_type": "timestamp with time zone"}, {"column_name": "package_id", "data_type": "text"}, {"column_name": "hub_id", "data_type": "text"}, {"column_name": "event_type", "data_type": "text"}]
```

## Run details

- Model: gemini-3.5-flash-lite, prompt version 6622ce94432b
- Tools: tools, 13 data tool calls
- Tokens: 176162 in, 2412 out
- Time: 23.7 s
- Ended because: diagnosis submitted and verified
