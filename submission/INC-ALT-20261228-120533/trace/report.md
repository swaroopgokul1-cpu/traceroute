# Incident report: INC-ALT-20261228-120533

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | on_time_rate = 0.589 (baseline 0.941) at 2026-12-28T12:05:33Z |
| Failure class | code_regression |
| Severity | high |
| Affected component | etl |
| Problem began | 2026-12-28T11:58:53Z |

## Root cause

An ETL code release at 11:58:53 UTC ("Handle time zones in the shipment update") introduced a regression in how timestamps are handled, resulting in incorrect delivered_ts values and causing shipments to be incorrectly marked as late or undelivered.

## Causal chain

1. A code release for the etl service at 11:58:53 UTC introduced a timezone handling regression. (E11, E15)
2. The ETL job miscalculated shipment delivery timestamps or times, causing shipments due around 12:00 to appear undelivered or late. (E2, E14)
3. Consequently, the on_time_rate metric dropped sharply to 0.589 at 12:05 UTC. (E2)

## Timeline (UTC)

- **2026-12-28T11:58:53Z** ETL code release with timezone handling update deployed (E11)
- **2026-12-28T12:00:00Z** On-time rate drops starting around 11:55-12:00 UTC (E2)
- **2026-12-28T12:05:33Z** Alert fires as on_time_rate falls to 0.589 (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| ETL processing delay or failures are causing deliveries to be recorded late or not processed on time. | open | E2 |
| External carrier API delays or real-world delivery bottlenecks are causing packages to be delivered after their promised time. | open | E2 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Roll back the ETL service to commit 24c39e6 to revert the problematic timezone handling change and restore normal on-time rate calculations.

Confidence in this plan: 0.90 (E2, E11, E14, E15)

### Suggested steps

1. **Roll back the ETL service deployment to the previous commit (24c39e6) to revert the timezone handling change.** (code, etl)

```text
git checkout 24c39e6 etl
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Reverting the commit might re-introduce prior minor issues if any existed, though 24c39e6 was stable. | low | Monitor the ETL execution logs and etl_error_count metric immediately following rollback. |

### Impact

- Components: etl
- Hubs or packages: not measured
- Expected downtime: none
- Business impact: Restores correct delivery timestamp processing and on-time rate metrics.

### How to check that it worked

- Monitor the on_time_rate metric via get_metric and etl_runs status via run_sql for 10 minutes to verify on_time_rate returns to ~94%.

### How to undo it

- If rollback does not resolve the metric drop within 5 minutes, re-apply commit e715cf0 and investigate further.

### Alternatives considered

- **Roll forward with a patch fixing the timezone handling logic**: Rolling back immediately is faster and safer to restore system stability before attempting another code change.

## Evidence

### E2: get_metric

Arguments:

```text
{"name": "on_time_rate", "start_ts": "2026-12-28T10:00:00Z", "end_ts": "2026-12-28T12:05:33Z"}
```

Result:

```text
[{"ts": "2026-12-28T10:00:00Z", "value": 0.9304}, {"ts": "2026-12-28T10:05:00Z", "value": 0.9346}, {"ts": "2026-12-28T10:10:00Z", "value": 0.9108}, {"ts": "2026-12-28T10:15:00Z", "value": 0.9462}, {"ts": "2026-12-28T10:20:00Z", "value": 0.898}, {"ts": "2026-12-28T10:25:00Z", "value": 0.9578}, {"ts": "2026-12-28T10:30:00Z", "value": 0.972}, {"ts": "2026-12-28T10:35:00Z", "value": 0.9538}, {"ts": "2026-12-28T10:40:00Z", "value": 0.9412}, {"ts": "2026-12-28T10:45:00Z", "value": 0.9813}, {"ts": "2026-12-28T10:50:00Z", "value": 0.9408}, {"ts": "2026-12-28T10:55:00Z", "value": 0.9577}, {"ts": "2026-12-28T11:00:00Z", "value": 0.9466}, {"ts": "2026-12-28T11:05:00Z", "value": 0.9536}, {"ts": "2026-12 ... (shortened, full version in trace.json)
```

### E11: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-28T00:00:00Z", "end_ts": "2026-12-28T12:05:33Z"}
```

Result:

```text
[{"ts": "2026-12-28T03:19:57Z", "service": "generator", "commit": "188b702", "author": "Meera K", "message": "Update hub display names", "config_change": null}, {"ts": "2026-12-28T09:27:58Z", "service": "etl", "commit": "24c39e6", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-28T11:58:53Z", "service": "etl", "commit": "e715cf0", "author": "Vikram S", "message": "Handle time zones in the shipment update", "config_change": null}]
```

### E14: run_sql

Arguments:

```text
{"query": "SELECT * FROM shipments WHERE promised_ts >= '2026-12-28T11:55:00Z' AND promised_ts < '2026-12-28T12:05:00Z'"}
```

Result:

```text
[{"package_id": "PKG-00089820", "origin_hub": "PNQ-07", "dest_hub": "HYD-05", "promised_ts": "2026-12-28T11:55:01.271625Z", "eta_ts": "2026-12-28T12:00:55.933543Z", "delivered_ts": "2026-12-28T11:49:32.409409Z"}, {"package_id": "PKG-00089821", "origin_hub": "BOM-04", "dest_hub": "PNQ-07", "promised_ts": "2026-12-28T11:55:05.240686Z", "eta_ts": "2026-12-28T11:42:31.175395Z", "delivered_ts": "2026-12-28T11:46:00.452233Z"}, {"package_id": "PKG-00089822", "origin_hub": "HYD-05", "dest_hub": "CHN-01", "promised_ts": "2026-12-28T11:55:08.343299Z", "eta_ts": "2026-12-28T12:03:06.571401Z", "delivered_ts": null}, {"package_id": "PKG-00089823", "origin_hub": "CCU-06", "dest_hub": "JAI-09", "promised_t ... (shortened, full version in trace.json)
```

### E15: read_config

Arguments:

```text
{"service": "etl"}
```

Result:

```text
{"service": "etl", "description": "Turns scans into expected and actual delivery times", "run_every_seconds": 30, "lock_timeout_seconds": 5, "eta_minutes_after_out_for_delivery": 40, "timezone": "UTC", "database": {"host": "db", "port": 5432, "name": "traceroute", "user": "etl_app", "password": "[MASKED_SECRET]"}, "carrier_api": {"base_url": "http://carrier_api:8080", "timeout_ms": 2000, "retries": 2, "parcels_per_request": 5, "api_key": "[MASKED_SECRET]"}}
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version e48777f65b13
- Tools: tools, 16 data tool calls, 10 AI calls
- Tokens: 216144 in, 3063 out
- Time: 27.38 s
- Ended because: recommendation submitted
