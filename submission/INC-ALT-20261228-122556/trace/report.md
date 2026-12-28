# Incident report: INC-ALT-20261228-122556

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | ingestion_lag_seconds = 93.672 (baseline 3.345) at 2026-12-28T12:25:56Z |
| Failure class | config_change |
| Severity | medium |
| Affected component | ingestion |
| Problem began | 2026-12-28T12:21:46Z |

## Root cause

An ingestion configuration change (commit 9f85209) increased label_attempts from 3 to 1000, causing ingestion to pause and retry unreadable package labels up to 1000 times rather than quarantining them promptly, leading to queued scans and a spike in ingestion lag.

## Causal chain

1. A config change deployed at 2026-12-28T12:21:46Z changed ingestion label_attempts from 3 to 1000. (E8, E9)
2. When encountering unreadable labels, ingestion retries them up to 1000 times with a 10-second pause between attempts instead of moving them to quarantine after 3 attempts. (E6, E9, E11)
3. This blocks the processing queue, causing scans to wait and increasing ingestion lag up to over 100 seconds. (E2, E5, E11)

## Timeline (UTC)

- **2026-12-28T12:21:46Z** Config change deployed increasing label_attempts to 1000 (E8)
- **2026-12-28T12:24:03Z** Ingestion encounters unreadable label and starts retrying up to 1000 times, causing queue buildup (E6)
- **2026-12-28T12:25:56Z** Ingestion lag alert fires as lag reaches ~94 seconds (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A config change in ingestion (increasing label_attempts from 3 to 1000) causes ingestion to block/retry on unreadable labels, building up a processing queue and increasing ingestion lag. | supported | E6, E8, E9, E11 |
| Database write performance degradation is causing general slowness across ingestion. | refuted | E4 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Revert ingestion label_attempts configuration from 1000 back to 3 to eliminate retry backlogs on unreadable labels.

Confidence in this plan: 0.95 (E2, E6, E8, E9, E11, E13)

### Suggested steps

1. **Revert label_attempts setting back to 3 to prevent excessive retries on unreadable labels.** (config, ingestion)

```text
label_attempts: 1000 -> 3
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Config change might not be picked up immediately without a service reload. | low | Verify service configuration and restart if necessary to apply changes. |

### Impact

- Components: ingestion, scan_events
- Hubs or packages: 12 unique packages affected by delayed ingestion during the incident window (E13)
- Expected downtime: none
- Business impact: Restores normal ingestion latency (~3s) and prevents queue backups caused by excessive retries on unreadable labels.

### How to check that it worked

- Check ingestion_lag_seconds metric and ensure it returns to the baseline of ~3 seconds. Check ingestion service logs to confirm unreadable labels are moved to quarantine after 3 attempts rather than retrying up to 1000 times. Wait 5 minutes after applying the change. For data completeness, verify via SQL query that all 12 affected packages have successfully completed ingestion without duplicate or missing scan events when compared against generator output logs.

### How to undo it

- If ingestion lag remains high after reverting, verify the configuration file syntax and restart the ingestion service. If issues persist, check database load.

### Alternatives considered

- **Keep label_attempts at 1000 to try harder on damaged labels**: Causes severe queue blocking and unacceptable ingestion lag for all subsequent scans.
- **Increase poll frequency of ingestion service**: Does not solve the root cause, which is the long retry pause and high attempt limit blocking the queue on unreadable labels.

## Evidence

### E2: get_metric

Arguments:

```text
{"end_ts": "2026-12-28T12:30:00Z", "start_ts": "2026-12-28T11:00:00Z", "name": "ingestion_lag_seconds"}
```

Result:

```text
[{"ts": "2026-12-28T11:00:00Z", "value": 3.34}, {"ts": "2026-12-28T11:05:00Z", "value": 3.37}, {"ts": "2026-12-28T11:10:00Z", "value": 3.35}, {"ts": "2026-12-28T11:15:00Z", "value": 3.37}, {"ts": "2026-12-28T11:20:00Z", "value": 3.34}, {"ts": "2026-12-28T11:25:00Z", "value": 3.36}, {"ts": "2026-12-28T11:30:00Z", "value": 3.35}, {"ts": "2026-12-28T11:35:00Z", "value": 3.31}, {"ts": "2026-12-28T11:40:00Z", "value": 3.31}, {"ts": "2026-12-28T11:45:00Z", "value": 3.32}, {"ts": "2026-12-28T11:50:00Z", "value": 3.35}, {"ts": "2026-12-28T11:55:00Z", "value": 3.31}, {"ts": "2026-12-28T12:00:00Z", "value": 3.36}, {"ts": "2026-12-28T12:05:00Z", "value": 3.28}, {"ts": "2026-12-28T12:10:00Z", "value": 3 ... (shortened, full version in trace.json)
```

### E5: run_sql

Arguments:

```text
{"query": "SELECT EXTRACT(EPOCH FROM (ingested_ts - event_ts)) AS lag_sec FROM scan_events WHERE ingested_ts >= '2026-12-28T12:20:00Z' ORDER BY ingested_ts DESC LIMIT 10"}
```

Result:

```text
[{"lag_sec": 106.446744}, {"lag_sec": 96.44382}, {"lag_sec": 87.203308}, {"lag_sec": 77.937332}, {"lag_sec": 68.4641}, {"lag_sec": 59.190755}, {"lag_sec": 49.900103}, {"lag_sec": 40.236235}, {"lag_sec": 31.240971}, {"lag_sec": 21.887934}]
```

### E6: read_logs

Arguments:

```text
{"level": null, "start_ts": "2026-12-28T12:15:00Z", "service": "ingestion", "end_ts": "2026-12-28T12:30:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:15:01Z", "service": "ingestion", "level": "INFO", "message": "Saved 118 scans, 0 waiting"}, {"ts": "2026-12-28T12:15:03Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00?#2237 from hub DEL-03 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T12:15:19Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00?#9884 from hub CHN-01 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T12:16:01Z", "service": "ingestion", "level": "INFO", "message": "Saved 140 scans, 0 waiting"}, {"ts": "2026-12-28T12:17:01Z", "service": "ingestion", "level": "INFO", "message": "Saved 128 scans, 0 waiting"}, {"ts": "2026-12 ... (shortened, full version in trace.json)
```

### E8: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-28T00:00:00Z", "end_ts": "2026-12-28T12:30:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T03:42:58Z", "service": "generator", "commit": "f3b5c99", "author": "Meera K", "message": "Update hub display names", "config_change": null}, {"ts": "2026-12-28T09:15:24Z", "service": "etl", "commit": "37dedee", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-28T12:21:46Z", "service": "ingestion", "commit": "9f85209", "author": "Vikram S", "message": "Try harder to read damaged labels", "config_change": {"label_attempts": {"from": 3, "to": 1000}}}]
```

### E9: read_config

Arguments:

```text
{"service": "ingestion"}
```

Result:

```text
{"service": "ingestion", "description": "Takes waiting scans in order, checks the label and saves them", "poll_every_seconds": 2, "batch_size": 2000, "label_attempts": 1000, "retry_pause_seconds": 10, "unreadable_labels": "quarantine", "timezone": "UTC", "database": {"host": "db", "port": 5432, "name": "traceroute", "user": "ingestion_app", "password": "[MASKED_SECRET]"}}
```

### E11: read_logs

Arguments:

```text
{"start_ts": "2026-12-28T12:20:00Z", "service": "ingestion", "level": "WARN", "end_ts": "2026-12-28T12:30:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:21:20Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00091?#7 from hub CHN-01 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T12:24:03Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009?#18 from hub BLR-02 unreadable, attempt 1 of 1000, retrying in 10s. 4 scans waiting, oldest 2s"}, {"ts": "2026-12-28T12:24:13Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009?#18 from hub BLR-02 unreadable, attempt 2 of 1000, retrying in 10s. 34 scans waiting, oldest 12s"}, {"ts": "2026-12-28T12:24:23Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009?#18 from hub BLR-02 unreadable, a ... (shortened, full version in trace.json)
```

### E12: get_service_health

Arguments:

```text
{"service": "db", "end_ts": "2026-12-28T12:30:00Z", "start_ts": "2026-12-28T11:00:00Z"}
```

Result:

```text
{"error_rate": null, "last_success_ts": "2026-12-28T12:26:24.089310Z", "latency_ms": null}
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version da6272184237
- Tools: tools, 13 data tool calls, 12 AI calls
- Tokens: 163769 in, 3447 out
- Time: 33.7 s
- Ended because: recommendation submitted
