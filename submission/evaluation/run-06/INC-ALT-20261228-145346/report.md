# Incident report: INC-ALT-20261228-145346

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | on_time_rate = 0.678 (baseline 0.941) at 2026-12-28T14:53:46Z |
| Failure class | code_regression |
| Severity | medium |
| Affected component | generator |
| Problem began | 2026-12-28T14:47:22Z |

## Root cause

A deployment in the generator service changed the scan event_type to uppercase 'DELIVERED', which the ETL parser did not handle, causing delivery events to be skipped and shipments to be marked undelivered.

## Causal chain

1. Generator deployed a commit changing scanner payload format to use uppercase 'DELIVERED' event type starting at 2026-12-28T14:47:22Z. (E9)
2. ETL service encountered unknown event_type 'DELIVERED' and skipped processing those scans. (E8)
3. Because delivery scans were skipped, delivery times were not recorded in shipments, causing parcels due to be marked as undelivered/late. (E6)
4. On-time delivery rate dropped to 0.678. (E2)

## Timeline (UTC)

- **2026-12-28T14:47:22Z** Generator deploy changed payload format to uppercase 'DELIVERED' (E9)
- **2026-12-28T14:47:41Z** ETL logs first warning of skipped scans with unknown event_type 'DELIVERED' (E8)
- **2026-12-28T14:53:46Z** On-time delivery rate metric drops and alert fires (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A generator config/code change sent uppercase event_type 'DELIVERED', which the ETL job's code does not recognize and skips, causing actual delivery times not to be populated. | supported | E9, E11 |
| Carrier API delayed delivery confirmation updates, making deliveries appear late. | refuted | E6 |
| The drop is an artifact of incomplete recent bucket data or normal fluctuation. | refuted | E5 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Roll back generator commit ca05618 to restore lowercase scan event types and backfill missing delivery timestamps in shipments.

Confidence in this plan: 0.95 (E8, E9, E11, E16)

### Suggested steps

1. **Roll back generator commit ca05618 to revert payload format back to version 2 (lowercase 'delivered'), OR update ETL service to parse uppercase 'DELIVERED'. Reverting generator commit ca05618 is the direct fix for the regression.** (code, generator)

```text
git revert ca05618
```

2. **Backfill/re-process missed delivery scans in shipments table for packages affected since 2026-12-28T14:47:22Z.** (data, shipments)

```text
UPDATE shipments s SET delivered_ts = se.event_ts FROM scan_events se WHERE s.package_id = se.package_id AND se.event_type IN ('DELIVERED', 'delivered') AND s.delivered_ts IS NULL AND se.event_ts >= '2026-12-28T14:47:22Z';
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Reverting generator commit could affect other changes in commit ca05618 if any. | low | Test rollback in staging or verify git diff before pushing. |

### Impact

- Components: generator, etl, shipments
- Hubs or packages: 160 parcels affected by skipped 'DELIVERED' scan events since 2026-12-28T14:47:22Z
- Expected downtime: none
- Business impact: Restores correct calculation of on-time delivery rates and ensures shipments display correct delivery timestamps.

### How to check that it worked

- Check ETL logs for cessation of 'unknown event_type' warnings.
- Verify via SQL that on-time delivery rate returns to normal (~0.94) and delivered_ts is populated for recent shipments.
- Wait 5 minutes after deploying the fix.

### How to undo it

- If rollback causes issues, halt the deployment change, keep the generator service in its pre-deploy safe state, and page the responsible engineer.

### Alternatives considered

- **Rollback generator commit ca05618**: Rolling back might revert intended v3 payload changes or other features; fixing ETL parser to accept both 'DELIVERED' and 'delivered' or updating generator back to 'delivered' is cleaner. However, fixing the ETL parser or rolling back the generator commit are both valid. Let's recommend updating generator to use lowercase 'delivered' or updating ETL to parse uppercase 'DELIVERED'. Actually, rolling back generator commit ca05618 or fixing the ETL parser. Let's recommend rollback generator commit ca05618.
- **Do nothing**: Leaves delivery scans unparsed and on-time delivery metrics permanently degraded.

## Evidence

### E2: get_metric

Arguments:

```text
{"name": "on_time_rate", "start_ts": "2026-12-28T12:00:00Z", "end_ts": "2026-12-28T14:53:46Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:00:00Z", "value": 0.9531}, {"ts": "2026-12-28T12:05:00Z", "value": 0.9554}, {"ts": "2026-12-28T12:10:00Z", "value": 0.9139}, {"ts": "2026-12-28T12:15:00Z", "value": 0.9653}, {"ts": "2026-12-28T12:20:00Z", "value": 0.9274}, {"ts": "2026-12-28T12:25:00Z", "value": 0.9035}, {"ts": "2026-12-28T12:30:00Z", "value": 0.9485}, {"ts": "2026-12-28T12:35:00Z", "value": 0.9343}, {"ts": "2026-12-28T12:40:00Z", "value": 0.9412}, {"ts": "2026-12-28T12:45:00Z", "value": 0.9392}, {"ts": "2026-12-28T12:50:00Z", "value": 0.9195}, {"ts": "2026-12-28T12:55:00Z", "value": 0.9182}, {"ts": "2026-12-28T13:00:00Z", "value": 0.9357}, {"ts": "2026-12-28T13:05:00Z", "value": 0.928}, {"ts": "2026-1 ... (shortened, full version in trace.json)
```

### E6: run_sql

Arguments:

```text
{"query": "SELECT count(*), avg(case when delivered_ts <= promised_ts then 1.0 else 0.0 end) as actual_otr FROM shipments WHERE promised_ts >= '2026-12-28T14:45:00Z' AND promised_ts < '2026-12-28T14:55:00Z';"}
```

Result:

```text
[{"count": 238, "actual_otr": 0.7394957983193278}]
```

### E8: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T14:53:46Z", "level": "WARN", "start_ts": "2026-12-28T14:00:00Z", "service": "etl"}
```

Result:

```text
[{"ts": "2026-12-28T14:47:41Z", "service": "etl", "level": "WARN", "message": "Skipped 2 scans with unknown event_type 'DELIVERED'"}, {"ts": "2026-12-28T14:48:11Z", "service": "etl", "level": "WARN", "message": "Skipped 15 scans with unknown event_type 'DELIVERED'"}, {"ts": "2026-12-28T14:48:41Z", "service": "etl", "level": "WARN", "message": "Skipped 9 scans with unknown event_type 'DELIVERED'"}, {"ts": "2026-12-28T14:49:11Z", "service": "etl", "level": "WARN", "message": "Skipped 14 scans with unknown event_type 'DELIVERED'"}, {"ts": "2026-12-28T14:49:41Z", "service": "etl", "level": "WARN", "message": "Skipped 10 scans with unknown event_type 'DELIVERED'"}, {"ts": "2026-12-28T14:50:11Z",  ... (shortened, full version in trace.json)
```

### E9: get_deploy_history

Arguments:

```text
{"end_ts": "2026-12-28T14:53:46Z", "start_ts": "2026-12-28T12:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T14:47:22Z", "service": "generator", "commit": "ca05618", "author": "Dev P", "message": "Move scanners to payload format v3", "config_change": {"payload_version": {"from": 2, "to": 3}}}]
```

### E11: run_sql

Arguments:

```text
{"query": "SELECT DISTINCT event_type FROM scan_events;"}
```

Result:

```text
[{"event_type": "DELIVERED"}, {"event_type": "arrived"}, {"event_type": "delivered"}, {"event_type": "departed"}, {"event_type": "out_for_delivery"}, {"event_type": "picked_up"}, {"event_type": "quarantined"}]
```

### E16: run_sql

Arguments:

```text
{"query": "SELECT count(DISTINCT s.package_id) as affected_packages FROM scan_events se JOIN shipments s ON se.package_id = s.package_id WHERE se.event_type = 'DELIVERED' AND se.event_ts >= '2026-12-28T14:47:22Z';"}
```

Result:

```text
[{"affected_packages": 160}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 16 data tool calls, 9 AI calls
- Tokens: 130344 in, 4060 out
- Time: 91.18 s
- Ended because: recommendation submitted
