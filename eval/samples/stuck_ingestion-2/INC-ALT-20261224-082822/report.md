# Incident report: INC-ALT-20261224-082822

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | ingestion_lag_seconds = 102.743 (baseline 3.351) at 2026-12-24T08:28:22Z |
| Failure class | config_change |
| Severity | medium |
| Affected component | ingestion |
| Problem began | 2026-12-24T08:26:25Z |

## Root cause

A configuration change increased label read retry attempts from 3 to 500, causing the ingestion service to block and queue scans for an extended period when encountering an unreadable label.

## Causal chain

1. A config change was deployed at 2026-12-24T08:25:57Z increasing label retry attempts from 3 to 500. (E7)
2. When an unreadable label was encountered at 2026-12-24T08:26:25Z, the ingestion service retried 500 times with a 10-second backoff. (E4)
3. This caused incoming scans to queue up behind the retrying scan, resulting in an ingestion lag spike of over 100 seconds. (E3, E4)

## Timeline (UTC)

- **2026-12-24T08:25:57Z** Config change deployed increasing label read retry attempts from 3 to 500 (E7)
- **2026-12-24T08:26:25Z** Ingestion service encounters unreadable scan label and begins long retry sequence with queue backup (E4)
- **2026-12-24T08:28:22Z** Alert triggered for high ingestion lag (103 seconds) (E3)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A configuration change increasing label read retry attempts from 3 to 500 caused ingestion to stall for over 100 seconds when encountering an unreadable label from hub BLR-02. | supported | E4, E7 |
| Database performance degradation caused writes to slow down across all scans, increasing ingestion lag. | refuted | none |

## Missing evidence

None listed.

## Evidence

### E3: run_sql

Arguments:

```text
{"query": "SELECT date_trunc('minute', ingested_ts) AS min, count(*), percentile_cont(0.95) WITHIN GROUP (ORDER BY ingested_ts - event_ts) AS lag_95 FROM scan_events WHERE ingested_ts >= '2026-12-24T08:00:00Z' GROUP BY 1 ORDER BY 1"}
```

Result:

```text
[{"min": "2026-12-24T08:00:00Z", "count": 173, "lag_95": 3.341647}, {"min": "2026-12-24T08:01:00Z", "count": 175, "lag_95": 3.404228}, {"min": "2026-12-24T08:02:00Z", "count": 165, "lag_95": 3.348906}, {"min": "2026-12-24T08:03:00Z", "count": 177, "lag_95": 3.313842}, {"min": "2026-12-24T08:04:00Z", "count": 161, "lag_95": 3.345364}, {"min": "2026-12-24T08:05:00Z", "count": 182, "lag_95": 3.356801}, {"min": "2026-12-24T08:06:00Z", "count": 181, "lag_95": 3.348983}, {"min": "2026-12-24T08:07:00Z", "count": 183, "lag_95": 3.348886}, {"min": "2026-12-24T08:08:00Z", "count": 166, "lag_95": 3.349283}, {"min": "2026-12-24T08:09:00Z", "count": 182, "lag_95": 3.344428}, {"min": "2026-12-24T08:10:00Z ... (shortened, full version in trace.json)
```

### E4: read_logs

Arguments:

```text
{"start_ts": "2026-12-24T07:30:00Z", "service": "ingestion", "end_ts": "2026-12-24T08:30:00Z", "level": null}
```

Result:

```text
[{"ts": "2026-12-24T07:30:13Z", "service": "ingestion", "level": "INFO", "message": "Saved 164 scans, 0 waiting"}, {"ts": "2026-12-24T07:30:16Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-?#090002 from hub BOM-04 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-24T07:31:13Z", "service": "ingestion", "level": "INFO", "message": "Saved 165 scans, 0 waiting"}, {"ts": "2026-12-24T07:31:46Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-000?#365 from hub PNQ-07 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-24T07:31:52Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00096?#1 from hub JAI-09 unreadable ... (shortened, full version in trace.json)
```

### E7: get_deploy_history

Arguments:

```text
{"end_ts": "2026-12-24T08:30:00Z", "start_ts": "2026-12-24T00:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T05:30:14Z", "service": "etl", "commit": "1379087", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-24T08:25:57Z", "service": "ingestion", "commit": "3ce9d60", "author": "Vikram S", "message": "Try harder to read damaged labels", "config_change": {"label_attempts": {"from": 3, "to": 500}}}]
```

## Run details

- Model: gemini-3.5-flash-lite, prompt version 6622ce94432b
- Tools: tools, 9 data tool calls
- Tokens: 60313 in, 1609 out
- Time: 11.72 s
- Ended because: diagnosis submitted and verified
