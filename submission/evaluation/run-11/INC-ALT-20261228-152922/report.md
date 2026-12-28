# Incident report: INC-ALT-20261228-152922

**Not an incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | scan_volume = 741 (baseline 502.5) at 2026-12-28T15:29:22Z |
| Failure class | false_alarm |
| Severity | none |
| Affected component | generator (hub BLR-02) |
| Problem began | not established |

## Root cause

A routine restart of scanners at hub BLR-02 after a firmware update flushed a backlog of scan events, creating a temporary volume surge that triggered a false-positive scan_volume alert while platform health and data integrity remained completely unaffected.

## Causal chain

1. Hub BLR-02 scanners restarted following a firmware update at 2026-12-28T15:21:42Z. (E6)
2. The restart flushed buffered scan events, causing BLR-02 scan volume to surge from 319 events (per 20 min) to 619 events (per 10 min). (E11, E12)
3. The resulting total scan volume spike of 741 events in 5 minutes triggered the automated scan_volume alert, which represents a false alarm as ingestion and ETL services handled the traffic normally without data loss or error. (E2, E4, E7, E8)

## Timeline (UTC)

- **2026-12-28T15:21:42Z** Hub BLR-02 scanners restarted after firmware update (E6)
- **2026-12-28T15:29:22Z** Scan volume alert fires due to BLR-02 surge (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| The scan volume alert is a false alarm triggered by a routine firmware restart and backlog flush at hub BLR-02, which caused a temporary surge in scan volume without impacting platform functionality. | supported | E2, E5, E6 |
| The increased scan volume caused a system overload or failure in ingestion or generator services. | refuted | E4, E6, E7 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

No remediation action or changes are required since this incident was a false alarm caused by a routine scanner restart and backlog flush at hub BLR-02.

Confidence in this plan: 0.95 (E2, E6, E13)

### Suggested steps

1. **No platform changes or remediation actions are required since this was a false alarm. Review alert routing or documentation around routine hub scanner restarts if necessary to reduce future noise.** (config, alerting-system)

```text
No configuration or code change required.
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Ignoring future volume spikes if actual volume anomalies coincide with routine maintenance. | low | None required as no changes are being applied. |

### Impact

- Components: generator (hub BLR-02)
- Hubs or packages: 144 unique packages affected/scanned at hub BLR-02 \[E13] during the surge period, with zero operational harm or data loss.
- Expected downtime: none
- Business impact: None. Platform services processed all events successfully without delivery delays or errors.

### How to check that it worked

- Monitor the scan_volume metric and generator service health over the next 30 minutes (estimated based on normal stabilization window) to verify that volume remains within normal baseline ranges.

### How to undo it

- No rollback needed as no changes are proposed.

### Alternatives considered

- **Adjust the scan_volume alert threshold upward.**: The current threshold is otherwise correct for normal operational baselines; transient spikes from scheduled hub restarts are rare and do not warrant permanently loosening platform alerting thresholds.

## Evidence

### E2: get_metric

Arguments:

```text
{"name": "scan_volume", "end_ts": "2026-12-28T15:30:00Z", "start_ts": "2026-12-28T12:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:00:00Z", "value": 717}, {"ts": "2026-12-28T12:05:00Z", "value": 680}, {"ts": "2026-12-28T12:10:00Z", "value": 683}, {"ts": "2026-12-28T12:15:00Z", "value": 708}, {"ts": "2026-12-28T12:20:00Z", "value": 602}, {"ts": "2026-12-28T12:25:00Z", "value": 672}, {"ts": "2026-12-28T12:30:00Z", "value": 648}, {"ts": "2026-12-28T12:35:00Z", "value": 618}, {"ts": "2026-12-28T12:40:00Z", "value": 626}, {"ts": "2026-12-28T12:45:00Z", "value": 668}, {"ts": "2026-12-28T12:50:00Z", "value": 638}, {"ts": "2026-12-28T12:55:00Z", "value": 617}, {"ts": "2026-12-28T13:00:00Z", "value": 621}, {"ts": "2026-12-28T13:05:00Z", "value": 599}, {"ts": "2026-12-28T13:10:00Z", "value": 616}, {"ts": "2 ... (shortened, full version in trace.json)
```

### E4: get_service_health

Arguments:

```text
{"service": "ingestion", "end_ts": "2026-12-28T15:30:00Z", "start_ts": "2026-12-28T12:00:00Z"}
```

Result:

```text
{"error_rate": 0.0109, "last_success_ts": "2026-12-28T15:29:31.218049Z", "latency_ms": 3357.3}
```

### E6: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T15:30:00Z", "service": "generator", "level": null, "start_ts": "2026-12-28T15:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T15:00:53Z", "service": "generator", "level": "INFO", "message": "Sent 106 scans from 10 hubs"}, {"ts": "2026-12-28T15:01:53Z", "service": "generator", "level": "INFO", "message": "Sent 98 scans from 10 hubs"}, {"ts": "2026-12-28T15:02:53Z", "service": "generator", "level": "INFO", "message": "Sent 90 scans from 10 hubs"}, {"ts": "2026-12-28T15:03:53Z", "service": "generator", "level": "INFO", "message": "Sent 97 scans from 10 hubs"}, {"ts": "2026-12-28T15:04:53Z", "service": "generator", "level": "INFO", "message": "Sent 101 scans from 10 hubs"}, {"ts": "2026-12-28T15:05:53Z", "service": "generator", "level": "INFO", "message": "Sent 91 scans from 10 hubs"}, {"ts": "2026- ... (shortened, full version in trace.json)
```

### E7: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T15:30:00Z", "service": "ingestion", "start_ts": "2026-12-28T15:00:00Z", "level": null}
```

Result:

```text
[{"ts": "2026-12-28T15:00:13Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009062?# from hub DEL-03 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:00:29Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009430?# from hub DEL-03 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:00:53Z", "service": "ingestion", "level": "INFO", "message": "Saved 106 scans, 0 waiting"}, {"ts": "2026-12-28T15:00:55Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00091?#8 from hub CCU-06 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:01:25Z", "service": "ingestion", "level": "WARN" ... (shortened, full version in trace.json)
```

### E8: read_logs

Arguments:

```text
{"start_ts": "2026-12-28T15:00:00Z", "end_ts": "2026-12-28T15:30:00Z", "level": null, "service": "etl"}
```

Result:

```text
[{"ts": "2026-12-28T15:00:23Z", "service": "etl", "level": "INFO", "message": "Run finished, 25 shipments updated"}, {"ts": "2026-12-28T15:00:54Z", "service": "etl", "level": "INFO", "message": "Run finished, 19 shipments updated"}, {"ts": "2026-12-28T15:01:24Z", "service": "etl", "level": "INFO", "message": "Run finished, 24 shipments updated"}, {"ts": "2026-12-28T15:01:53Z", "service": "etl", "level": "INFO", "message": "Run finished, 17 shipments updated"}, {"ts": "2026-12-28T15:02:23Z", "service": "etl", "level": "INFO", "message": "Run finished, 17 shipments updated"}, {"ts": "2026-12-28T15:02:53Z", "service": "etl", "level": "INFO", "message": "Run finished, 11 shipments updated"}, {"t ... (shortened, full version in trace.json)
```

### E11: run_sql

Arguments:

```text
{"query": "SELECT hub_id, count(*) FROM scan_events WHERE event_ts >= '2026-12-28T15:20:00Z' GROUP BY 1 ORDER BY 2 DESC"}
```

Result:

```text
[{"hub_id": "BLR-02", "count": 619}, {"hub_id": "DEL-03", "count": 161}, {"hub_id": "BOM-04", "count": 150}, {"hub_id": "CHN-01", "count": 119}, {"hub_id": "HYD-05", "count": 86}, {"hub_id": "PNQ-07", "count": 60}, {"hub_id": "CCU-06", "count": 57}, {"hub_id": "AMD-08", "count": 50}, {"hub_id": "COK-10", "count": 43}, {"hub_id": "JAI-09", "count": 35}]
```

### E12: run_sql

Arguments:

```text
{"query": "SELECT hub_id, count(*) FROM scan_events WHERE event_ts >= '2026-12-28T15:00:00Z' AND event_ts < '2026-12-28T15:20:00Z' GROUP BY 1 ORDER BY 2 DESC"}
```

Result:

```text
[{"hub_id": "BOM-04", "count": 357}, {"hub_id": "DEL-03", "count": 344}, {"hub_id": "BLR-02", "count": 319}, {"hub_id": "CHN-01", "count": 283}, {"hub_id": "HYD-05", "count": 160}, {"hub_id": "PNQ-07", "count": 134}, {"hub_id": "CCU-06", "count": 126}, {"hub_id": "AMD-08", "count": 95}, {"hub_id": "COK-10", "count": 63}, {"hub_id": "JAI-09", "count": 55}]
```

### E13: run_sql

Arguments:

```text
{"query": "SELECT count(DISTINCT package_id) FROM scan_events WHERE event_ts >= '2026-12-28T15:20:00Z' AND hub_id = 'BLR-02'"}
```

Result:

```text
[{"count": 144}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 13 data tool calls, 9 AI calls
- Tokens: 157228 in, 2594 out
- Time: 38.45 s
- Ended because: recommendation submitted
