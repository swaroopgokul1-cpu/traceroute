# Incident report: INC-ALT-20261224-080231

**Real incident. Diagnosis supported, confidence 0.90.**

| | |
|---|---|
| Alert | on_time_rate = 0.625 (baseline 0.94) at 2026-12-24T08:02:31Z |
| Failure class | data_quality |
| Severity | medium |
| Affected component | generator |
| Problem began | 2026-12-24T07:56:06Z |

## Root cause

A configuration/code change in the generator service (moving scanners to payload format v3) introduced an incompatible event type format ('DELIVERED') that the ETL pipeline could not parse, causing delivery scan records to be skipped and leading to an artificially degraded on-time delivery rate.

## Causal chain

1. At 07:56:06Z, the generator service deployed payload format v3 (commit 1317b30), changing how scan events and event types are sent. (E6)
2. The ingestion and ETL services encountered unknown event type 'DELIVERED' and skipped processing these delivery scans starting right after the deploy. (E7)
3. Because delivery scans were skipped and not processed into shipments, deliveries were not recorded, leading to a drop in the on-time delivery rate at 07:55 and 08:00 UTC. (E1, E7)

## Timeline (UTC)

- **2026-12-24T07:55:00Z** On-time delivery rate drops to 0.8676 and then 0.625, triggering the alert (E1)
- **2026-12-24T07:56:06Z** Generator service deployed payload format v3 (commit 1317b30) (E6)
- **2026-12-24T07:56:25Z** ETL logs begin showing skipped scans with unknown event type 'DELIVERED' (E7)

## Hypotheses considered

| Hypothesis | Status | Evidence |
|---|---|---|
| The deploy of payload format v3 in the generator service at 07:56:06Z changed the event type format (e.g. sending 'DELIVERED' instead of expected types), causing the ETL job to skip these scans and report them as unknown event types, resulting in delayed/unrecorded delivery updates and a drop in the on-time delivery rate. | supported | E6, E7 |
| The low on-time rate is a temporary fluctuation or incomplete data artifact in the most recent buckets. | refuted | E1, E5 |

## Missing evidence

None listed.

## Evidence

### E1: get_metric

Arguments:

```text
{"name": "on_time_rate", "end_ts": "2026-12-24T08:05:00Z", "start_ts": "2026-12-24T06:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T06:00:00Z", "value": 0.9213}, {"ts": "2026-12-24T06:05:00Z", "value": 0.9449}, {"ts": "2026-12-24T06:10:00Z", "value": 0.9244}, {"ts": "2026-12-24T06:15:00Z", "value": 0.9435}, {"ts": "2026-12-24T06:20:00Z", "value": 0.9467}, {"ts": "2026-12-24T06:25:00Z", "value": 0.9091}, {"ts": "2026-12-24T06:30:00Z", "value": 0.9214}, {"ts": "2026-12-24T06:35:00Z", "value": 0.9353}, {"ts": "2026-12-24T06:40:00Z", "value": 0.9416}, {"ts": "2026-12-24T06:45:00Z", "value": 0.8976}, {"ts": "2026-12-24T06:50:00Z", "value": 0.9583}, {"ts": "2026-12-24T06:55:00Z", "value": 0.9762}, {"ts": "2026-12-24T07:00:00Z", "value": 0.9568}, {"ts": "2026-12-24T07:05:00Z", "value": 0.9379}, {"ts": "2026- ... (shortened, full version in trace.json)
```

### E6: get_deploy_history

Arguments:

```text
{"end_ts": "2026-12-24T08:30:00Z", "start_ts": "2026-12-24T00:00:00Z"}
```

Result:

```text
[{"ts": "2026-12-24T04:41:52Z", "service": "etl", "commit": "f96295a", "author": "Vikram S", "message": "Remove unused helper code", "config_change": null}, {"ts": "2026-12-24T07:56:06Z", "service": "generator", "commit": "1317b30", "author": "Asha R", "message": "Move scanners to payload format v3", "config_change": {"payload_version": {"from": 2, "to": 3}}}]
```

### E7: read_logs

Arguments:

```text
{"end_ts": "2026-12-24T08:10:00Z", "start_ts": "2026-12-24T07:40:00Z", "service": "etl", "level": null}
```

Result:

```text
[{"ts": "2026-12-24T07:40:21Z", "service": "etl", "level": "INFO", "message": "Run finished, 31 shipments updated"}, {"ts": "2026-12-24T07:40:51Z", "service": "etl", "level": "INFO", "message": "Run finished, 27 shipments updated"}, {"ts": "2026-12-24T07:41:21Z", "service": "etl", "level": "INFO", "message": "Run finished, 17 shipments updated"}, {"ts": "2026-12-24T07:41:51Z", "service": "etl", "level": "INFO", "message": "Run finished, 25 shipments updated"}, {"ts": "2026-12-24T07:42:21Z", "service": "etl", "level": "INFO", "message": "Run finished, 31 shipments updated"}, {"ts": "2026-12-24T07:42:51Z", "service": "etl", "level": "INFO", "message": "Run finished, 19 shipments updated"}, {"t ... (shortened, full version in trace.json)
```

## Run details

- Model: gemini-3.5-flash-lite, prompt version 6622ce94432b
- Tools: tools, 9 data tool calls
- Tokens: 51498 in, 1713 out
- Time: 13.51 s
- Ended because: diagnosis submitted and verified
