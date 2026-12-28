# Incident report: INC-ALT-20261228-145832

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | ingestion_lag_seconds = 80.264 (baseline 3.353) at 2026-12-28T14:58:32Z |
| Failure class | infrastructure |
| Severity | high |
| Affected component | database storage |
| Problem began | 2026-12-28T14:56:00Z |

## Root cause

Underlying database storage infrastructure degraded, causing extremely high disk write latency (average disk wait 2275 ms vs normally 4 ms), which stalled ingestion writes and spiked ingestion lag.

## Causal chain

1. Database disk wait time increased significantly from 4ms to 2275ms, causing slow writes. (E6)
2. Ingestion worker thread writes to the database slowly, backing up waiting scans and raising ingestion lag to ~80-100 seconds. (E5, E6)

## Timeline (UTC)

- **2026-12-28T14:56:40Z** Ingestion lag metrics and logs indicate slow database disk writes beginning around 14:56 UTC. (E6)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| Database disk performance degradation or storage bottleneck is slowing down ingestion writes. | supported | E6 |
| Upstream generator or network throttling is delaying scan transmission. | refuted | none |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Address the underlying database storage bottleneck by investigating disk I/O performance and increasing IOPS/storage capacity to eliminate write latency spikes.

Confidence in this plan: 0.85 (E6, E10)

### Suggested steps

1. **Inspect database storage I/O performance, check for disk saturation, and scale up IOPS or storage tier if necessary.** (infra, database storage)

```text
Inspect storage volume IOPS and scale disk performance tier to resolve high disk wait times (2275 ms).
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Brief I/O latency spikes during storage reconfiguration. | low | Perform storage scaling adjustments during low-traffic windows if possible or use zero-downtime volume resizing. |

### Impact

- Components: database storage, ingestion service
- Hubs or packages: 42 scans were affected by elevated lag > 30s during the incident period starting 2026-12-28T14:56:00Z \[E10]
- Expected downtime: None expected for the application layer; storage scaling/maintenance may require brief I/O throttling.
- Business impact: Elevated disk wait times caused ingestion delays of up to 100 seconds for incoming package scans, delaying real-time tracking updates.

### How to check that it worked

- Monitor ingestion lag metric using get_metric to ensure values return to the baseline of ~3 seconds.
- Check ingestion service logs via read_logs to verify that 'Slow database write' warnings cease.

### How to undo it

- Revert storage volume configuration changes if performance degrades further, and contact the infrastructure engineering team.

### Alternatives considered

- **Restart ingestion service**: Restarting ingestion will not fix the underlying database disk storage bottleneck, as the bottleneck lies in storage I/O capacity.

## Evidence

### E5: run_sql

Arguments:

```text
{"query": "SELECT EXTRACT(EPOCH FROM (ingested_ts - event_ts)) AS lag_sec, event_type, COUNT(*) FROM scan_events WHERE event_ts >= '2026-12-28T14:50:00Z' AND ingested_ts IS NOT NULL GROUP BY 1, 2 ORDER BY 1 DESC LIMIT 20"}
```

Result:

```text
[{"lag_sec": 100.348917, "event_type": "delivered", "count": 1}, {"lag_sec": 99.697442, "event_type": "picked_up", "count": 1}, {"lag_sec": 99.331999, "event_type": "out_for_delivery", "count": 1}, {"lag_sec": 99.288005, "event_type": "departed", "count": 1}, {"lag_sec": 99.011976, "event_type": "out_for_delivery", "count": 1}, {"lag_sec": 98.036072, "event_type": "delivered", "count": 1}, {"lag_sec": 97.852162, "event_type": "arrived", "count": 1}, {"lag_sec": 97.727025, "event_type": "arrived", "count": 1}, {"lag_sec": 96.84569, "event_type": "arrived", "count": 1}, {"lag_sec": 96.575195, "event_type": "arrived", "count": 1}, {"lag_sec": 81.192627, "event_type": "out_for_delivery", "count" ... (shortened, full version in trace.json)
```

### E6: read_logs

Arguments:

```text
{"level": null, "service": "ingestion", "start_ts": "2026-12-28T14:50:00Z", "end_ts": "2026-12-28T15:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T14:50:33Z", "service": "ingestion", "level": "INFO", "message": "Saved 90 scans, 0 waiting"}, {"ts": "2026-12-28T14:51:33Z", "service": "ingestion", "level": "INFO", "message": "Saved 101 scans, 0 waiting"}, {"ts": "2026-12-28T14:51:43Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-0009062?# from hub DEL-03 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T14:52:33Z", "service": "ingestion", "level": "INFO", "message": "Saved 106 scans, 0 waiting"}, {"ts": "2026-12-28T14:53:33Z", "service": "ingestion", "level": "INFO", "message": "Saved 106 scans, 0 waiting"}, {"ts": "2026-12-28T14:53:39Z", "service": "ingestion", "level": "WARN",  ... (shortened, full version in trace.json)
```

### E10: run_sql

Arguments:

```text
{"query": "SELECT COUNT(*) AS affected_scans FROM scan_events WHERE event_ts >= '2026-12-28T14:56:00Z' AND ingested_ts IS NOT NULL AND EXTRACT(EPOCH FROM (ingested_ts - event_ts)) > 30"}
```

Result:

```text
[{"affected_scans": 42}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 10 data tool calls, 7 AI calls
- Tokens: 74563 in, 1626 out
- Time: 17.56 s
- Ended because: recommendation submitted
