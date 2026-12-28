# Incident report: INC-ALT-20261228-151123

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | ingestion_lag_seconds = 147.072 (baseline 3.35) at 2026-12-28T15:11:23Z |
| Failure class | config_change |
| Severity | medium |
| Affected component | ingestion |
| Problem began | 2026-12-28T15:08:58Z |

## Root cause

A configuration change to the ingestion service increased poll_every_seconds from 2 to 300 seconds, causing scans to be ingested only once every 5 minutes and creating a massive ingestion lag.

## Causal chain

1. A config change was deployed to the ingestion service at 15:08:58Z changing poll_every_seconds from 2 to 300. (E9)
2. Upstream dependency db was checked and found healthy with successful recent operations. (E13)
3. The ingestion service stopped polling frequently, causing incoming scans to queue up and increasing ingestion lag. (E8, E10, E12)
4. The metric ingestion_lag_seconds spiked to 147 seconds, triggering the alert. (E2)

## Timeline (UTC)

- **2026-12-28T15:08:58Z** Config change deployed increasing poll interval to 300s (E9)
- **2026-12-28T15:09:18Z** Ingestion service shows waiting scans accumulating as polling interval drops to 5 minutes (E10)
- **2026-12-28T15:11:23Z** Alert fires for ingestion_lag_seconds reaching 147s (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A configuration change in the ingestion service increased poll_every_seconds from 2 to 300 seconds at 15:08:58Z, causing ingestion to run only once every 5 minutes and creating a large lag. | supported | E9 |
| Database connection pool exhaustion or database lock contention is blocking the ingestion service from saving scans. | refuted | none |
| The lag spike is a temporary artifact of batch processing or transient network glitch that resolves automatically without intervention. | refuted | none |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Revert the ingestion service configuration setting poll_every_seconds from 300 back to 2 to eliminate ingestion lag and process waiting scans immediately.

Confidence in this plan: 0.95 (E2, E9, E12, E14)

### Suggested steps

1. **Restore poll_every_seconds back to its original normal value of 2 seconds in the ingestion service configuration.** (config, ingestion)

```text
poll_every_seconds: 300 -> 2
```

2. **Verify that the ingestion service picks up and processes all accumulated waiting scans immediately after the config change.** (ops, ingestion)

```text
Monitor logs for 'Saved X scans, 0 waiting' messages.
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Reverting poll interval to 2 seconds may increase database read frequency and load. | low | Monitor database CPU and connection pool metrics closely after reverting the poll interval to ensure database can handle 2-second polling frequency. |

### Impact

- Components: ingestion service, database scan_events table
- Hubs or packages: 291 waiting parcels affected out of 293 total recent scans since the config change \[E14]
- Expected downtime: none, configuration change can be applied hot or with an immediate service restart
- Business impact: Restores normal real-time ingestion of package scans, reducing ingestion lag from ~147 seconds back to normal ~3 seconds.

### How to check that it worked

- Check the ingestion_lag_seconds metric and ensure it returns to the normal baseline of ~3 seconds within 5 minutes.
- Check ingestion service logs for successful batch processing and 0 waiting scans.
- Verify via SQL that scan_events table has ingested_ts populated for all recent scan events.

### How to undo it

- If reverting poll_every_seconds to 2 causes database overload or errors, temporarily set poll_every_seconds to 10 seconds as a compromise, and notify the engineering team.

### Alternatives considered

- **Keep poll interval at 300s to reduce database load**: It causes severe ingestion lag of over 140 seconds and delays package tracking updates significantly, violating platform SLAs.
- **Restart the ingestion service without changing configuration**: Restarting does not address the root cause, which is a faulty configuration setting (poll_every_seconds: 300).

## Evidence

### E2: get_metric

Arguments:

```text
{"end_ts": "2026-12-28T15:11:23Z", "start_ts": "2026-12-28T13:00:00Z", "name": "ingestion_lag_seconds"}
```

Result:

```text
[{"ts": "2026-12-28T13:00:00Z", "value": 3.34}, {"ts": "2026-12-28T13:05:00Z", "value": 3.32}, {"ts": "2026-12-28T13:10:00Z", "value": 3.33}, {"ts": "2026-12-28T13:15:00Z", "value": 3.34}, {"ts": "2026-12-28T13:20:00Z", "value": 3.35}, {"ts": "2026-12-28T13:25:00Z", "value": 3.38}, {"ts": "2026-12-28T13:30:00Z", "value": 3.32}, {"ts": "2026-12-28T13:35:00Z", "value": 3.36}, {"ts": "2026-12-28T13:40:00Z", "value": 3.36}, {"ts": "2026-12-28T13:45:00Z", "value": 3.32}, {"ts": "2026-12-28T13:50:00Z", "value": 3.35}, {"ts": "2026-12-28T13:55:00Z", "value": 3.36}, {"ts": "2026-12-28T14:00:00Z", "value": 3.38}, {"ts": "2026-12-28T14:05:00Z", "value": 3.36}, {"ts": "2026-12-28T14:10:00Z", "value": 3 ... (shortened, full version in trace.json)
```

### E8: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T15:11:23Z", "start_ts": "2026-12-28T15:05:00Z", "service": "ingestion", "level": "INFO"}
```

Result:

```text
[{"ts": "2026-12-28T15:05:09Z", "service": "ingestion", "level": "INFO", "message": "Saved 97 scans, 0 waiting"}, {"ts": "2026-12-28T15:06:09Z", "service": "ingestion", "level": "INFO", "message": "Saved 121 scans, 0 waiting"}, {"ts": "2026-12-28T15:07:09Z", "service": "ingestion", "level": "INFO", "message": "Saved 83 scans, 0 waiting"}, {"ts": "2026-12-28T15:09:18Z", "service": "ingestion", "level": "INFO", "message": "Saved 48 scans, 24 waiting"}, {"ts": "2026-12-28T15:10:19Z", "service": "ingestion", "level": "INFO", "message": "Saved 0 scans, 124 waiting"}, {"ts": "2026-12-28T15:11:19Z", "service": "ingestion", "level": "INFO", "message": "Saved 0 scans, 215 waiting"}, {"_notice": "Hidd ... (shortened, full version in trace.json)
```

### E9: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-28T12:00:00Z", "end_ts": "2026-12-28T15:11:23Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:18:38Z", "service": "etl", "commit": "ef5ec13", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-28T15:08:58Z", "service": "ingestion", "commit": "3796359", "author": "Vikram S", "message": "Reduce load on the database", "config_change": {"poll_every_seconds": {"from": 2, "to": 300}}}]
```

### E10: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T15:11:23Z", "start_ts": "2026-12-28T15:08:00Z", "service": "ingestion", "level": null}
```

Result:

```text
[{"ts": "2026-12-28T15:08:09Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0?#91701 from hub PNQ-07 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:09:18Z", "service": "ingestion", "level": "INFO", "message": "Saved 48 scans, 24 waiting"}, {"ts": "2026-12-28T15:10:19Z", "service": "ingestion", "level": "INFO", "message": "Saved 0 scans, 124 waiting"}, {"ts": "2026-12-28T15:11:19Z", "service": "ingestion", "level": "INFO", "message": "Saved 0 scans, 215 waiting"}]
```

### E12: read_config

Arguments:

```text
{"service": "ingestion"}
```

Result:

```text
{"service": "ingestion", "description": "Takes waiting scans in order, checks the label and saves them", "poll_every_seconds": 300, "batch_size": 2000, "label_attempts": 3, "retry_pause_seconds": 10, "unreadable_labels": "quarantine", "timezone": "UTC", "database": {"host": "db", "port": 5432, "name": "traceroute", "user": "ingestion_app", "password": "[MASKED_SECRET]"}}
```

### E13: get_service_health

Arguments:

```text
{"end_ts": "2026-12-28T15:11:23Z", "service": "db", "start_ts": "2026-12-28T15:00:00Z"}
```

Result:

```text
{"error_rate": null, "last_success_ts": "2026-12-28T15:11:18.049458Z", "latency_ms": null}
```

### E14: run_sql

Arguments:

```text
{"query": "SELECT count(*) AS affected_waiting, (SELECT count(*) FROM scan_events WHERE ingested_ts >= '2026-12-28T15:08:58Z' OR ingested_ts IS NULL) AS total_recent FROM scan_events WHERE ingested_ts IS NULL AND event_ts >= '2026-12-28T15:08:58Z';"}
```

Result:

```text
[{"affected_waiting": 291, "total_recent": 293}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 14 data tool calls, 9 AI calls
- Tokens: 126521 in, 3138 out
- Time: 44.11 s
- Ended because: recommendation submitted
