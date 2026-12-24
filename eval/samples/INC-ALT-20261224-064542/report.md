# Incident report: INC-ALT-20261224-064542

**Real incident. Diagnosis supported, confidence 1.00.**

| | |
|---|---|
| Alert | etl_error_count = 3 (baseline 0.003) at 2026-12-24T06:45:42Z |
| Failure class | code_regression |
| Severity | medium |
| Affected component | etl |
| Problem began | 2026-12-24T06:44:02Z |

## Root cause

A code regression in the ETL service deploy introduced a query referencing a non-existent database column (e.scan_ts instead of event_ts), causing continuous ETL run failures.

## Causal chain

1. A code deploy at 2026-12-24T06:44:02Z updated the ETL job to use a non-existent column e.scan_ts. (E5)
2. Subsequent ETL runs failed starting at 2026-12-24T06:44:21Z with column e.scan_ts does not exist errors. (E4, E6)
3. This triggered the etl_error_count alert. (E1)

## Timeline (UTC)

- **2026-12-24T06:44:02Z** ETL service deploy with commit d6c1bd1 ('Use new scan time column in shipment update') (E5)
- **2026-12-24T06:44:21Z** First failed ETL run (Run 8643) with error 'column e.scan_ts does not exist' (E4)
- **2026-12-24T06:45:42Z** ETL error count alert triggered (E1)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A recent code change or ETL update introduced a query referencing a non-existent column e.scan_ts. | supported | E5, E6 |
| An upstream schema modification or table alteration dropped the scan_ts column from scan_events or a related view/table. | refuted | E5, E6 |

## Missing evidence

None listed.

## Evidence

### E1: get_metric

Arguments:

```text
{"end_ts": "2026-12-24T07:00:00Z", "name": "etl_error_count", "start_ts": "2026-12-24T05:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T05:00:00Z", "value": 0}, {"ts": "2026-12-24T05:05:00Z", "value": 0}, {"ts": "2026-12-24T05:10:00Z", "value": 0}, {"ts": "2026-12-24T05:15:00Z", "value": 0}, {"ts": "2026-12-24T05:20:00Z", "value": 0}, {"ts": "2026-12-24T05:25:00Z", "value": 0}, {"ts": "2026-12-24T05:30:00Z", "value": 0}, {"ts": "2026-12-24T05:35:00Z", "value": 0}, {"ts": "2026-12-24T05:40:00Z", "value": 0}, {"ts": "2026-12-24T05:45:00Z", "value": 0}, {"ts": "2026-12-24T05:50:00Z", "value": 0}, {"ts": "2026-12-24T05:55:00Z", "value": 0}, {"ts": "2026-12-24T06:00:00Z", "value": 0}, {"ts": "2026-12-24T06:05:00Z", "value": 0}, {"ts": "2026-12-24T06:10:00Z", "value": 0}, {"ts": "2026-12-24T06:15:00Z", "value": ... (shortened, full version in trace.json)
```

### E4: run_sql

Arguments:

```text
{"query": "SELECT run_id, started_ts, finished_ts, status, rows_processed, error FROM etl_runs WHERE started_ts >= '2026-12-24T05:00:00Z' ORDER BY started_ts DESC;"}
```

Result:

```text
[{"run_id": 8645, "started_ts": "2026-12-24T06:45:21.972350Z", "finished_ts": "2026-12-24T06:45:21.975570Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8644, "started_ts": "2026-12-24T06:44:51.968842Z", "finished_ts": "2026-12-24T06:44:51.972846Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8643, "started_ts": "2026-12-24T06:44:21.968420Z", "finished_ts": "2026-12-24T06:44:21.975507Z", "status": "failed", "rows_processed": 0, "error": "column e.scan_ts does not exist"}, {"run_id": 8642, "started_ts": "2026-12-24T06:43:51.963221Z", "finished_ts": "2026-12-24T06:43:51.969596Z", "status": ... (shortened, full version in trace.json)
```

### E5: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-24T05:00:00Z", "end_ts": "2026-12-24T07:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T06:44:02Z", "service": "etl", "commit": "d6c1bd1", "author": "Asha R", "message": "Use new scan time column in shipment update", "config_change": null}]
```

### E6: read_logs

Arguments:

```text
{"start_ts": "2026-12-24T06:30:00Z", "service": "etl", "level": "ERROR", "end_ts": "2026-12-24T07:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T06:44:21Z", "service": "etl", "level": "ERROR", "message": "Run 8643 failed: column e.scan_ts does not exist"}, {"ts": "2026-12-24T06:44:51Z", "service": "etl", "level": "ERROR", "message": "Run 8644 failed: column e.scan_ts does not exist"}, {"ts": "2026-12-24T06:45:21Z", "service": "etl", "level": "ERROR", "message": "Run 8645 failed: column e.scan_ts does not exist"}, {"ts": "2026-12-24T06:45:51Z", "service": "etl", "level": "ERROR", "message": "Run 8646 failed: column e.scan_ts does not exist"}]
```

## Run details

- Model: gemini-3.5-flash-lite, prompt version 2aaa94da8f8f
- Tools: tools, 6 data tool calls
- Tokens: 54456 in, 1398 out
- Time: 20.14 s
- Ended because: diagnosis submitted and verified
