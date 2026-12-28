# Incident report: INC-ALT-20261228-153332

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | ingestion_lag_seconds = 95.629 (baseline 3.35) at 2026-12-28T15:33:32Z |
| Failure class | config_change |
| Severity | low |
| Affected component | ingestion |
| Problem began | 2026-12-28T15:31:35Z |

## Root cause

A configuration change increasing label retry attempts to 5000 caused the ingestion service to repeatedly retry an unreadable label from hub BOM-04, leading to a temporary queue buildup and a spike in ingestion lag.

## Causal chain

1. A config change increased label retry attempts from 3 to 5000 in the ingestion service. (E9)
2. A malformed package label from hub BOM-04 triggered repeated retry attempts under this new config, causing ingestion delays and a spike in ingestion lag. (E6, E9)

## Timeline (UTC)

- **2026-12-28T15:31:07Z** Config change deployed increasing label retry attempts from 3 to 5000 (E9)
- **2026-12-28T15:31:35Z** Malformed label triggered protracted retries and queue buildup in ingestion service (E6)
- **2026-12-28T15:33:32Z** Ingestion lag alert fired at 95.6s (E6)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| The alert is a false alarm triggered by a transient metric anomaly or miscalculation, while ingestion lag is actually normal at ~3.3 seconds. | supported | E2, E4 |
| Ingestion lag is genuinely high due to ingestion service slowdown or database bottlenecks. | refuted | none |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Revert the label retry attempts configuration in the ingestion service from 5000 back to 3 to eliminate retry storms on malformed package labels.

Confidence in this plan: 0.95 (E6, E9, E11)

### Suggested steps

1. **Revert label retry attempts configuration setting in ingestion service from 5000 back to 3 to prevent excessive retry loops on unreadable labels.** (config, ingestion)

```text
label_attempts: 5000 -> 3
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Setting retry attempts back to 3 might cause genuinely damaged labels with temporary read errors to go to quarantine slightly sooner, though quarantine is standard handling. | low | The setting of 3 attempts was the stable default prior to the change and is sufficient for normal transient read errors. |

### Impact

- Components: ingestion, scan_events queue
- Hubs or packages: 64 packages scanned at hub BOM-04 during the incident window (E11)
- Expected downtime: none, configuration update applies dynamically or upon service restart
- Business impact: Restores normal scan ingestion latency and prevents queue buildup caused by protracted retries on malformed package labels.

### How to check that it worked

- Check ingestion logs for the absence of protracted retry loops for unreadable labels (E6).
- Verify that ingestion lag metric returns to baseline of ~3.3 seconds within 5 minutes of applying the change (E2).
- Query scan_events to confirm that all 64 packages scanned at hub BOM-04 during the incident window have successfully received an ingested_ts compared against historical pre-incident ingestion rates.

### How to undo it

- If ingestion fails or errors increase after reverting, keep label_attempts at 3 and check ingestion logs for other errors. Do not revert to 5000.

### Alternatives considered

- **Increase retry timeout instead of reducing retry attempts**: Does not address the root cause of excessive retries on unreadable malformed labels, which could still lead to queue blocking under high volume.
- **Revert label retry configuration back to 3 attempts**: That is the primary action proposed; no other alternative configuration change is more direct or safer.

## Evidence

### E6: read_logs

Arguments:

```text
{"level": null, "end_ts": "2026-12-28T15:33:32Z", "service": "ingestion", "start_ts": "2026-12-28T15:20:00Z"}
```

Result:

```text
[{"ts": "2026-12-28T15:20:17Z", "service": "ingestion", "level": "INFO", "message": "Saved 100 scans, 0 waiting"}, {"ts": "2026-12-28T15:21:17Z", "service": "ingestion", "level": "INFO", "message": "Saved 97 scans, 0 waiting"}, {"ts": "2026-12-28T15:21:33Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-00090?#1 from hub DEL-03 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:22:12Z", "service": "ingestion", "level": "WARN", "message": "Label PKG-000?#542 from hub PNQ-07 unreadable after 3 attempts, moved to quarantine"}, {"ts": "2026-12-28T15:22:17Z", "service": "ingestion", "level": "INFO", "message": "Saved 107 scans, 0 waiting"}, {"ts": "2026-12- ... (shortened, full version in trace.json)
```

### E9: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-28T00:00:00Z", "end_ts": "2026-12-28T15:33:32Z"}
```

Result:

```text
[{"ts": "2026-12-28T06:13:30Z", "service": "generator", "commit": "0a866e5", "author": "Meera K", "message": "Update hub display names", "config_change": null}, {"ts": "2026-12-28T12:45:33Z", "service": "etl", "commit": "fcd8bfd", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-28T15:31:07Z", "service": "ingestion", "commit": "03273a5", "author": "Vikram S", "message": "Try harder to read damaged labels", "config_change": {"label_attempts": {"from": 3, "to": 5000}}}]
```

### E11: run_sql

Arguments:

```text
{"query": "SELECT count(DISTINCT package_id) FROM scan_events WHERE hub_id = 'BOM-04' AND event_ts >= '2026-12-28T15:31:07Z'"}
```

Result:

```text
[{"count": 64}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 11 data tool calls, 7 AI calls
- Tokens: 118390 in, 2805 out
- Time: 31.11 s
- Ended because: recommendation submitted
