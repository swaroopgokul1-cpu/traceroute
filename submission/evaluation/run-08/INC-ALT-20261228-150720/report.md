# Incident report: INC-ALT-20261228-150720

**Real incident. Diagnosis supported, confidence 0.95.**

| | |
|---|---|
| Alert | on_time_rate = 0.512 (baseline 0.94) at 2026-12-28T15:07:20Z |
| Failure class | infrastructure |
| Severity | high |
| Affected component | etl |
| Problem began | 2026-12-28T15:00:18Z |

## Root cause

The ETL service lost database access due to password authentication failure for user etl_app following password expiration at 2026-12-28T15:00:18Z, preventing ETL runs from processing shipment updates while upstream db and carrier_api services remained healthy.

## Causal chain

1. The database password for user etl_app expired at 2026-12-28T15:00:18Z, while db and carrier_api services remained healthy. (E6, E9, E10)
2. Starting at 15:00:45Z, ETL runs failed with password authentication errors and could not update shipments. (E6)
3. Without ETL processing updates, shipment delivery records stopped updating, causing the on-time delivery rate metric to drop. (E2, E6)

## Timeline (UTC)

- **2026-12-28T14:59:55Z** Database notice logged that password for user etl_app expires (E6)
- **2026-12-28T15:00:45Z** ETL run fails with password authentication error (E6)
- **2026-12-28T15:07:20Z** Alert fires for low on_time_rate (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| ETL job is failing to connect to the database due to password authentication failure for user etl_app starting at 15:00:18Z, causing shipment deliveries to stop processing and appear delayed or missing | supported | E6 |
| Real-world carrier delays are causing actual delivery times to exceed promised times | refuted | E6 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Rotate and update the expired database password for user etl_app so that ETL service can successfully connect and process shipment records.

Confidence in this plan: 0.95 (E2, E6, E9, E10, E12)

### Suggested steps

1. **Update the database password for user etl_app in the database and configure the ETL service with the new valid credentials.** (config, etl)

```text
ALTER USER etl_app WITH PASSWORD 'new_secure_password'; update etl service config credential for user etl_app
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Typo in password application could cause prolonged downtime. | low | Verify the new password matches in both database and application configuration before restarting ETL. |

### Impact

- Components: etl, db
- Hubs or packages: 43 shipments (package IDs with promised_ts between 15:00:00Z and 15:07:20Z with unrecorded delivery status) \[E12]
- Expected downtime: None (ETL runs will resume immediately upon credential update)
- Business impact: Restores ETL processing capability, allowing incoming scan events to be processed and shipment delivery statuses to be updated correctly.

### How to check that it worked

- Check etl service logs for successful 'Run finished' messages.
- Verify via SQL query over shipments that pending delivery updates are processed and on_time_rate metric returns to baseline (~94%) within 10 minutes of resuming ETL runs.

### How to undo it

- If the new credentials fail authentication, revert the etl configuration to the previous configuration (noting that the expired password cannot be reused) or contact database administrator to reset credentials.

### Alternatives considered

- **Restart ETL service without updating credentials**: Restarting the service would not resolve the root cause of password authentication failure for user etl_app.
- **Do nothing and wait for credentials to auto-renew**: Credentials do not auto-renew and ETL runs will continue to fail indefinitely.

## Evidence

### E2: get_metric

Arguments:

```text
{"name": "on_time_rate", "start_ts": "2026-12-28T12:00:00Z", "end_ts": "2026-12-28T15:07:20Z"}
```

Result:

```text
[{"ts": "2026-12-28T12:00:00Z", "value": 0.9268}, {"ts": "2026-12-28T12:05:00Z", "value": 0.9318}, {"ts": "2026-12-28T12:10:00Z", "value": 0.9515}, {"ts": "2026-12-28T12:15:00Z", "value": 0.9509}, {"ts": "2026-12-28T12:20:00Z", "value": 0.9429}, {"ts": "2026-12-28T12:25:00Z", "value": 0.9478}, {"ts": "2026-12-28T12:30:00Z", "value": 0.963}, {"ts": "2026-12-28T12:35:00Z", "value": 0.932}, {"ts": "2026-12-28T12:40:00Z", "value": 0.9291}, {"ts": "2026-12-28T12:45:00Z", "value": 0.9638}, {"ts": "2026-12-28T12:50:00Z", "value": 0.9037}, {"ts": "2026-12-28T12:55:00Z", "value": 0.9364}, {"ts": "2026-12-28T13:00:00Z", "value": 0.9362}, {"ts": "2026-12-28T13:05:00Z", "value": 0.937}, {"ts": "2026-12- ... (shortened, full version in trace.json)
```

### E6: read_logs

Arguments:

```text
{"start_ts": "2026-12-28T14:00:00Z", "service": "etl", "end_ts": "2026-12-28T15:07:20Z", "level": null}
```

Result:

```text
[{"ts": "2026-12-28T14:00:06Z", "service": "etl", "level": "INFO", "message": "Run finished, 30 shipments updated"}, {"ts": "2026-12-28T14:00:36Z", "service": "etl", "level": "INFO", "message": "Run finished, 29 shipments updated"}, {"ts": "2026-12-28T14:01:06Z", "service": "etl", "level": "INFO", "message": "Run finished, 24 shipments updated"}, {"ts": "2026-12-28T14:01:36Z", "service": "etl", "level": "INFO", "message": "Run finished, 20 shipments updated"}, {"ts": "2026-12-28T14:02:06Z", "service": "etl", "level": "INFO", "message": "Run finished, 19 shipments updated"}, {"ts": "2026-12-28T14:02:37Z", "service": "etl", "level": "INFO", "message": "Run finished, 26 shipments updated"}, {"t ... (shortened, full version in trace.json)
```

### E9: get_service_health

Arguments:

```text
{"start_ts": "2026-12-28T14:00:00Z", "end_ts": "2026-12-28T15:07:20Z", "service": "db"}
```

Result:

```text
{"error_rate": null, "last_success_ts": "2026-12-28T15:07:18.065382Z", "latency_ms": null}
```

### E10: get_service_health

Arguments:

```text
{"service": "carrier_api", "end_ts": "2026-12-28T15:07:20Z", "start_ts": "2026-12-28T14:00:00Z"}
```

Result:

```text
{"error_rate": 0.0, "last_success_ts": "2026-12-28T15:01:15Z", "latency_ms": 84.7}
```

### E12: run_sql

Arguments:

```text
{"query": "SELECT count(*) AS total_shipments_unprocessed FROM shipments WHERE delivered_ts IS NULL AND promised_ts >= '2026-12-28T15:00:00Z' AND promised_ts <= '2026-12-28T15:07:20Z'"}
```

Result:

```text
[{"total_shipments_unprocessed": 43}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 12 data tool calls, 9 AI calls
- Tokens: 290895 in, 2731 out
- Time: 32.77 s
- Ended because: recommendation submitted
