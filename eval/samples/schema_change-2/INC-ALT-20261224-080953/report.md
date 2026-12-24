# Incident report: INC-ALT-20261224-080953

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | on_time_rate = 0.667 (baseline 0.941) at 2026-12-24T08:09:53Z |
| Failure class | upstream_source |
| Severity | high |
| Affected component | generator |
| Problem began | 2026-12-24T08:03:43Z |

## Root cause

The generator service was updated to payload format v3, causing delivery scan events to be emitted with uppercase 'DELIVERED' instead of lowercase 'delivered', which the ETL service failed to process.

## Causal chain

1. A generator deployment at 2026-12-24T08:03:43Z changed payload format to v3, which started emitting scan events with uppercase event_type 'DELIVERED' instead of lowercase 'delivered'. (E9, E10, E11)
2. The ETL service encountered these uppercase 'DELIVERED' events and logged warnings skipping them because it expected lowercase 'delivered'. (E8)
3. Consequently, delivery scans were not processed into shipments table, causing shipments to remain uncredited as delivered and dropping the on-time delivery rate. (E1, E5, E8)

## Timeline (UTC)

- **2026-12-24T08:03:43Z** Generator deployment to payload format v3 occurred, changing scan event type format to uppercase 'DELIVERED'. (E9)
- **2026-12-24T08:04:03Z** ETL service began logging warnings about skipped scans with unknown event_type 'DELIVERED'. (E8)
- **2026-12-24T08:09:53Z** Alert fired for low on_time_rate as deliveries failed to register. (E1)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| A generator update (payload format v3 change) at 08:03:43Z started emitting delivery scans as uppercase 'DELIVERED' instead of lowercase 'delivered', which the ETL job's string matching does not recognize and skips. | supported | E8, E9, E10 |
| An ETL code regression introduced strict case-sensitive checks or dropped 'DELIVERED' handling. | refuted | E9 |

## Missing evidence

None listed.

## Evidence

### E1: get_metric

Arguments:

```text
{"start_ts": "2026-12-24T06:00:00Z", "name": "on_time_rate", "end_ts": "2026-12-24T08:10:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T06:00:00Z", "value": 0.9353}, {"ts": "2026-12-24T06:05:00Z", "value": 0.9291}, {"ts": "2026-12-24T06:10:00Z", "value": 0.9076}, {"ts": "2026-12-24T06:15:00Z", "value": 0.9412}, {"ts": "2026-12-24T06:20:00Z", "value": 0.9328}, {"ts": "2026-12-24T06:25:00Z", "value": 0.9156}, {"ts": "2026-12-24T06:30:00Z", "value": 0.9697}, {"ts": "2026-12-24T06:35:00Z", "value": 0.9701}, {"ts": "2026-12-24T06:40:00Z", "value": 0.9542}, {"ts": "2026-12-24T06:45:00Z", "value": 0.9412}, {"ts": "2026-12-24T06:50:00Z", "value": 0.9839}, {"ts": "2026-12-24T06:55:00Z", "value": 0.9455}, {"ts": "2026-12-24T07:00:00Z", "value": 0.9467}, {"ts": "2026-12-24T07:05:00Z", "value": 0.9613}, {"ts": "2026- ... (shortened, full version in trace.json)
```

### E5: run_sql

Arguments:

```text
{"query": "SELECT date_trunc('minute', promised_ts) AS bucket, count(*) AS total_shipments, count(*) FILTER (WHERE delivered_ts <= promised_ts) AS delivered_on_time, round(count(*) FILTER (WHERE delivered_ts <= promised_ts)::numeric / nullif(count(*), 0), 4) AS calc_on_time_rate FROM shipments WHERE promised_ts >= '2026-12-24T08:00:00Z' AND promised_ts < '2026-12-24T08:10:00Z' GROUP BY 1 ORDER BY 1;"}
```

Result:

```text
[{"bucket": "2026-12-24T08:00:00Z", "total_shipments": 33, "delivered_on_time": 33, "calc_on_time_rate": 1}, {"bucket": "2026-12-24T08:01:00Z", "total_shipments": 35, "delivered_on_time": 31, "calc_on_time_rate": 0.8857}, {"bucket": "2026-12-24T08:02:00Z", "total_shipments": 26, "delivered_on_time": 25, "calc_on_time_rate": 0.9615}, {"bucket": "2026-12-24T08:03:00Z", "total_shipments": 23, "delivered_on_time": 20, "calc_on_time_rate": 0.8696}, {"bucket": "2026-12-24T08:04:00Z", "total_shipments": 27, "delivered_on_time": 24, "calc_on_time_rate": 0.8889}, {"bucket": "2026-12-24T08:05:00Z", "total_shipments": 27, "delivered_on_time": 25, "calc_on_time_rate": 0.9259}, {"bucket": "2026-12-24T08: ... (shortened, full version in trace.json)
```

### E8: read_logs

Arguments:

```text
{"end_ts": "2026-12-24T08:10:00Z", "level": null, "service": "etl", "start_ts": "2026-12-24T08:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T08:00:29Z", "service": "etl", "level": "INFO", "message": "Run finished, 29 shipments updated"}, {"ts": "2026-12-24T08:00:58Z", "service": "etl", "level": "INFO", "message": "Run finished, 24 shipments updated"}, {"ts": "2026-12-24T08:01:29Z", "service": "etl", "level": "INFO", "message": "Run finished, 28 shipments updated"}, {"ts": "2026-12-24T08:01:58Z", "service": "etl", "level": "INFO", "message": "Run finished, 31 shipments updated"}, {"ts": "2026-12-24T08:02:29Z", "service": "etl", "level": "INFO", "message": "Run finished, 23 shipments updated"}, {"ts": "2026-12-24T08:03:03Z", "service": "etl", "level": "INFO", "message": "Run 8641 finished, 0 shipments updated"}, ... (shortened, full version in trace.json)
```

### E9: get_deploy_history

Arguments:

```text
{"start_ts": "2026-12-24T00:00:00Z", "end_ts": "2026-12-24T08:10:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T04:34:19Z", "service": "etl", "commit": "ebf577f", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-24T08:03:43Z", "service": "generator", "commit": "a9fd823", "author": "Asha R", "message": "Move scanners to payload format v3", "config_change": {"payload_version": {"from": 2, "to": 3}}}]
```

### E10: run_sql

Arguments:

```text
{"query": "SELECT event_type, count(*) FROM scan_events WHERE event_ts >= '2026-12-24T08:00:00Z' GROUP BY 1;"}
```

Result:

```text
[{"event_type": "delivered", "count": 91}, {"event_type": "picked_up", "count": 257}, {"event_type": "quarantined", "count": 15}, {"event_type": "arrived", "count": 556}, {"event_type": "departed", "count": 285}, {"event_type": "out_for_delivery", "count": 276}, {"event_type": "DELIVERED", "count": 177}]
```

### E11: run_sql

Arguments:

```text
{"query": "SELECT event_type, count(*) FROM scan_events WHERE event_ts >= '2026-12-24T06:00:00Z' AND event_ts < '2026-12-24T08:00:00Z' GROUP BY 1;"}
```

Result:

```text
[{"event_type": "out_for_delivery", "count": 3377}, {"event_type": "departed", "count": 3573}, {"event_type": "delivered", "count": 3262}, {"event_type": "picked_up", "count": 3364}, {"event_type": "quarantined", "count": 202}, {"event_type": "arrived", "count": 6955}]
```

## Run details

- Model: gemini-3.5-flash-lite, prompt version 6622ce94432b
- Tools: tools, 12 data tool calls
- Tokens: 57315 in, 1978 out
- Time: 14.25 s
- Ended because: diagnosis submitted and verified
