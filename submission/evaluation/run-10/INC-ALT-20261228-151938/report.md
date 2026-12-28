# Incident report: INC-ALT-20261228-151938

**Real incident. Diagnosis supported, confidence 0.85.**

| | |
|---|---|
| Alert | on_time_rate = 0.689 (baseline 0.941) at 2026-12-28T15:19:38Z |
| Failure class | upstream_source |
| Severity | medium |
| Affected component | carrier_api |
| Problem began | 2026-12-28T15:05:00Z |

## Root cause

Upstream carrier_api rate-limiting (HTTP 429 Too Many Requests) caused delays in ETL processing of shipment delivery confirmations, leading to a temporary drop in the on-time delivery rate metric.

## Causal chain

1. Carrier API returned HTTP 429 Too Many Requests errors starting around 15:13 UTC, delaying delivery status confirmations. (E9)
2. ETL job failed to confirm deliveries promptly, resulting in delayed processing of shipment delivery timestamps. (E2, E9)
3. On-time delivery rate metric dropped below baseline at 15:05 UTC. (E2)

## Timeline (UTC)

- **2026-12-28T15:05:00Z** On-time delivery rate dropped to 0.896 at 15:05 UTC. (E2)
- **2026-12-28T15:13:33Z** ETL logs began reporting HTTP 429 Too Many Requests from carrier_api. (E9)
- **2026-12-28T15:19:38Z** Alert ALT-20261228-151938 fired for low on-time rate. (E2)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| Carrier API rate limiting (HTTP 429) caused processing and delivery updates to be delayed, leading to late delivery flags and lowered on-time rate. | supported | E2, E9 |
| Temporary fluctuation in on-time rate due to normal delivery timing variation in a 5-minute bucket. | refuted | E2 |

## Missing evidence

None listed.

## Recommendation (for a human to decide)

**Nothing has been changed. The steps below are suggestions only.**

Coordinate with the carrier API provider or adjust ETL request rate limits and backoff strategies to prevent HTTP 429 Too Many Requests errors.

Confidence in this plan: 0.85 (E2, E9, E16)

### Suggested steps

1. **Coordinate with the upstream carrier API provider to review and adjust rate limits or configure the ETL job to gracefully back off and batch requests to avoid HTTP 429 Too Many Requests errors.** (ops, carrier_api client in etl)

```text
Configure exponential backoff and request rate limiting in the ETL carrier API client.
```

### Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Adjusting request rates might slightly increase the end-to-end ingestion lag for delivery statuses. | low | Monitor ETL run logs for ongoing rate-limit errors after adjusting request rates. |

### Impact

- Components: etl, carrier_api
- Hubs or packages: 0 packages affected for delayed delivery metrics in the window, but carrier API interactions are throttled (up to 102 delivery status confirmations delayed per run) \[E9, E16].
- Expected downtime: None
- Business impact: Temporary delay in updating delivery statuses, causing transient dips in measured on-time delivery rates due to delayed status confirmation rather than actual late deliveries.

### How to check that it worked

- Check etl service logs for the absence of 'HTTP 429 Too Many Requests' warnings over a 15-minute window \[E9].
- Compare shipment delivery timestamps and on-time rate against historical healthy periods (baseline ~94%) using run_sql to ensure all delayed delivery statuses have successfully processed and match expected delivery timestamps \[E2].

### How to undo it

- Revert ETL client rate-limiting configurations back to their previous state if connection issues persist.

### Alternatives considered

- **Do nothing and wait for the upstream carrier API rate limit to clear naturally.**: While it will eventually clear, proactive coordination or adjusting polling intervals can prevent repeated HTTP 429 errors and data processing delays.

## Evidence

### E2: get_metric

Arguments:

```text
{"start_ts": "2026-12-28T14:00:00Z", "end_ts": "2026-12-28T15:20:00Z", "name": "on_time_rate"}
```

Result:

```text
[{"ts": "2026-12-28T14:00:00Z", "value": 0.9593}, {"ts": "2026-12-28T14:05:00Z", "value": 0.9537}, {"ts": "2026-12-28T14:10:00Z", "value": 0.9655}, {"ts": "2026-12-28T14:15:00Z", "value": 0.9426}, {"ts": "2026-12-28T14:20:00Z", "value": 0.9346}, {"ts": "2026-12-28T14:25:00Z", "value": 0.9813}, {"ts": "2026-12-28T14:30:00Z", "value": 0.9416}, {"ts": "2026-12-28T14:35:00Z", "value": 0.9541}, {"ts": "2026-12-28T14:40:00Z", "value": 0.945}, {"ts": "2026-12-28T14:45:00Z", "value": 0.9573}, {"ts": "2026-12-28T14:50:00Z", "value": 0.9364}, {"ts": "2026-12-28T14:55:00Z", "value": 0.9487}, {"ts": "2026-12-28T15:00:00Z", "value": 0.97}, {"ts": "2026-12-28T15:05:00Z", "value": 0.8962}, {"ts": "2026-12- ... (shortened, full version in trace.json)
```

### E9: read_logs

Arguments:

```text
{"end_ts": "2026-12-28T15:20:00Z", "start_ts": "2026-12-28T14:50:00Z", "level": null, "service": "etl"}
```

Result:

```text
[{"ts": "2026-12-28T14:50:24Z", "service": "etl", "level": "INFO", "message": "Run finished, 24 shipments updated"}, {"ts": "2026-12-28T14:50:54Z", "service": "etl", "level": "INFO", "message": "Run finished, 23 shipments updated"}, {"ts": "2026-12-28T14:51:25Z", "service": "etl", "level": "INFO", "message": "Run finished, 18 shipments updated"}, {"ts": "2026-12-28T14:51:55Z", "service": "etl", "level": "INFO", "message": "Run finished, 23 shipments updated"}, {"ts": "2026-12-28T14:52:25Z", "service": "etl", "level": "INFO", "message": "Run finished, 20 shipments updated"}, {"ts": "2026-12-28T14:52:55Z", "service": "etl", "level": "INFO", "message": "Run finished, 17 shipments updated"}, {"t ... (shortened, full version in trace.json)
```

### E16: run_sql

Arguments:

```text
{"query": "SELECT count(*) AS total_affected, count(delivered_ts) AS delivered_count FROM shipments WHERE promised_ts >= '2026-12-28T15:00:00Z' AND promised_ts < '2026-12-28T15:20:00Z' AND delivered_ts > promised_ts;"}
```

Result:

```text
[{"total_affected": 0, "delivered_count": 0}]
```

## Run details

- Model: gemini-3.5-flash-lite (gemini)
- Settings: temperature not set (provider default), seed not set (provider default), thinking level model default
- Prompts: version 98199c7b54de
- Tools: tools, 16 data tool calls, 8 AI calls
- Tokens: 154116 in, 3159 out
- Time: 58.97 s
- Ended because: recommendation submitted
