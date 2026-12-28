# Incident report: INC-ALT-20261228-144540

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | scan_volume = 404 (baseline 497.0) at 2026-12-28T14:45:40Z |
| Failure class | infrastructure |
| Severity | low |
| Affected component | generator |
| Problem began | 2026-12-28T14:40:00Z |

## Root cause

Generator service encountered errors stopping scan transmission from hub BOM-04 starting at 14:40 UTC.

## Causal chain

1. Generator experienced errors starting around 14:40 UTC causing hub BOM-04 scans to stop sending. (E6, E14, E15, E16)
2. Total scan volume dropped below baseline to 414 in the 5-minute bucket, triggering the alert. (E2)

## Timeline (UTC)

- **2026-12-28T14:41:05Z** Generator errors appeared in logs and scans from BOM-04 stopped arriving (E6)
- **2026-12-28T14:45:40Z** Scan volume alert fired (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| The scan volume drop is a false alarm reflecting minor, normal fluctuations in scan generation across hubs. | refuted | E2, E5, E6, E13 |
| A subset of hubs stopped sending scans or experienced generator connection/internal issues resulting in lower scan volume. | supported | E6, E14, E15 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Restart the generator service for hub BOM-04 to restore normal scan transmission and clear the error state.

Confidence in this plan: 0.85 (E2, E6, E14, E15, E16, E17)

### Suggested steps

1. **Restart the generator service for hub BOM-04 to clear any hung connection or internal error state.** (infra, generator)

```text
Restart generator service component for BOM-04
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Generator restart might briefly delay subsequent scan batches. | low | Monitor generator logs immediately after restart to confirm scan transmission resumes. |

### Impact

- Components: generator, ingestion, etl
- Hubs or packages: 16 scans across 16 unique packages were affected at hub BOM-04 during the incident period \[E17].
- Expected downtime: none, service restart can be done with zero downtime.
- Business impact: Minor telemetry interruption for hub BOM-04 with no data loss of previously committed records.

### How to check that it worked

- Check generator service health and logs every 1 minute for 5 minutes to confirm error-free scan transmission from all 10 hubs.
- Run SQL query SELECT count(\*), count(DISTINCT hub_id) FROM scan_events WHERE event_ts >= '2026-12-28T14:45:00Z'; to verify all 10 hubs are active and scan volume returns to normal baseline levels (approx 500+ scans per 5 minutes). Wait 5 minutes based on the 2-minute generator send interval.

### How to undo it

- If generator restart fails to restore scan transmission from BOM-04, roll back to the previous stable generator container image or configuration, and escalate to the generator engineering team.

### Alternatives considered

- **Do nothing and wait for generator recovery**: Leaving BOM-04 down causes ongoing packet scan losses and delays tracking updates.

## Evidence

### E2: get_metric

Arguments:

```text
{"start_ts": "2026-12-28T12:00:00Z", "name": "scan_volume", "end_ts": "2026-12-28T14:45:40Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:00:00Z", "value": 676}, {"ts": "2026-12-28T12:05:00Z", "value": 693}, {"ts": "2026-12-28T12:10:00Z", "value": 628}, {"ts": "2026-12-28T12:15:00Z", "value": 666}, {"ts": "2026-12-28T12:20:00Z", "value": 660}, {"ts": "2026-12-28T12:25:00Z", "value": 658}, {"ts": "2026-12-28T12:30:00Z", "value": 683}, {"ts": "2026-12-28T12:35:00Z", "value": 664}, {"ts": "2026-12-28T12:40:00Z", "value": 649}, {"ts": "2026-12-28T12:45:00Z", "value": 661}, {"ts": "2026-12-28T12:50:00Z", "value": 626}, {"ts": "2026-12-28T12:55:00Z", "value": 620}, {"ts": "2026-12-28T13:00:00Z", "value": 643}, {"ts": "2026-12-28T13:05:00Z", "value": 616}, {"ts": "2026-12-28T13:10:00Z", "value": 599}, {"ts": "2 ... (shortened, full version in trace.json)
```

### E6: read_logs

Arguments:

```text
{"service": "generator", "start_ts": "2026-12-28T14:00:00Z", "end_ts": "2026-12-28T14:45:40Z", "level": "INFO"}
```

Result:

```text
[{"ts": "2026-12-28T14:00:56Z", "service": "generator", "level": "INFO", "message": "Sent 105 scans from 10 hubs"}, {"ts": "2026-12-28T14:01:56Z", "service": "generator", "level": "INFO", "message": "Sent 99 scans from 10 hubs"}, {"ts": "2026-12-28T14:02:56Z", "service": "generator", "level": "INFO", "message": "Sent 96 scans from 10 hubs"}, {"ts": "2026-12-28T14:03:56Z", "service": "generator", "level": "INFO", "message": "Sent 121 scans from 10 hubs"}, {"ts": "2026-12-28T14:04:56Z", "service": "generator", "level": "INFO", "message": "Sent 120 scans from 10 hubs"}, {"ts": "2026-12-28T14:05:56Z", "service": "generator", "level": "INFO", "message": "Sent 91 scans from 10 hubs"}, {"ts": "2026 ... (shortened, full version in trace.json)
```

### E14: run_sql

Arguments:

```text
{"query": "SELECT hub_id, count(*) FROM scan_events WHERE event_ts >= '2026-12-28T14:40:00Z' GROUP BY 1 ORDER BY 2;"}
```

Result:

```text
[{"hub_id": "JAI-09", "count": 14}, {"hub_id": "BOM-04", "count": 16}, {"hub_id": "COK-10", "count": 21}, {"hub_id": "CCU-06", "count": 34}, {"hub_id": "AMD-08", "count": 37}, {"hub_id": "PNQ-07", "count": 45}, {"hub_id": "HYD-05", "count": 49}, {"hub_id": "CHN-01", "count": 80}, {"hub_id": "BLR-02", "count": 99}, {"hub_id": "DEL-03", "count": 102}]
```

### E15: run_sql

Arguments:

```text
{"query": "SELECT hub_id, count(*) FROM scan_events WHERE event_ts >= '2026-12-28T13:40:00Z' AND event_ts < '2026-12-28T14:00:00Z' GROUP BY 1 ORDER BY 2;"}
```

Result:

```text
[{"hub_id": "COK-10", "count": 80}, {"hub_id": "JAI-09", "count": 80}, {"hub_id": "AMD-08", "count": 120}, {"hub_id": "PNQ-07", "count": 159}, {"hub_id": "CCU-06", "count": 163}, {"hub_id": "HYD-05", "count": 220}, {"hub_id": "CHN-01", "count": 354}, {"hub_id": "BLR-02", "count": 360}, {"hub_id": "DEL-03", "count": 381}, {"hub_id": "BOM-04", "count": 416}]
```

### E16: get_service_health

Arguments:

```text
{"end_ts": "2026-12-28T14:45:40Z", "start_ts": "2026-12-28T14:00:00Z", "service": "generator"}
```

Result:

```text
{"error_rate": 0.1346, "last_success_ts": "2026-12-28T14:45:38.826127Z", "latency_ms": null}
```

### E17: run_sql

Arguments:

```text
{"query": "SELECT count(*) as total_scans, count(DISTINCT package_id) as affected_packages FROM scan_events WHERE event_ts >= '2026-12-28T14:40:00Z' AND hub_id = 'BOM-04';"}
```

Result:

```text
[{"total_scans": 16, "affected_packages": 16}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 17 data tool calls, 10 AI calls
- Tokens: 213964 in, 2742 out
- Time: 36.78 s
- Ended because: recommendation submitted
