# Approval package: INC-ALT-20261224-080953

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** PENDING: waiting for a human decision

Version 1, created 2026-12-28T11:51:35Z

## Summary

SAMPLE: let ETL accept event types in any letter case, then process the skipped delivery scans again.

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: upstream_source, severity high |
| Where | generator |
| When it began | 2026-12-24T08:03:43Z |
| Why | The generator service was updated to payload format v3, causing delivery scan events to be emitted with uppercase 'DELIVERED' instead of lowercase 'delivered', which the ETL service failed to process. |
| Confidence in the diagnosis | 90% |

**From cause to symptom:**

1. A generator deployment at 2026-12-24T08:03:43Z changed payload format to v3, which started emitting scan events with uppercase event_type 'DELIVERED' instead of lowercase 'delivered'. (E9, E10, E11)
2. The ETL service encountered these uppercase 'DELIVERED' events and logged warnings skipping them because it expected lowercase 'delivered'. (E8)
3. Consequently, delivery scans were not processed into shipments table, causing shipments to remain uncredited as delivered and dropping the on-time delivery rate. (E1, E5, E8)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E1 | get_metric | on_time_rate: 25 points, lowest 0.9076, highest 0.9839, last 0.9236 |
| E5 | run_sql | 10 rows. Last: bucket=2026-12-24T08:09:00Z, total_shipments=24, delivered_on_time=10, calc_on_time_rate=0.4167 |
| E8 | read_logs | etl log: 31 lines, 12 warnings or errors. Example: Skipped 14 scans with unknown event_type 'DELIVERED' |
| E9 | get_deploy_history | 2 rows. Last: ts=2026-12-24T08:03:43Z, service=generator, commit=a9fd823, author=Asha R, message=Move scanners to payload format v3, config_change={'payload_version': {'from': 2, 'to': 3}} |
| E10 | run_sql | 7 rows. Last: event_type=DELIVERED, count=177 |
| E11 | run_sql | 6 rows. Last: event_type=arrived, count=6955 |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 85%

**Step 1: Make ETL ignore letter case in event types**

Target: etl. Type of change: code.

```text
- event_type = 'delivered'
+ lower(event_type) = 'delivered'
```

**Step 2: Process the skipped delivery scans again**

Target: etl. Type of change: data.

```text
Run ETL once more for scans received since 2026-12-24T08:03:43Z.
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Processing scans twice could record a delivery twice | medium | Only update shipments that have no delivered_ts yet |
| Format v3 may contain other differences | medium | Compare a sample of old and new events before the change |

## Impact

| Area | Expected impact |
|---|---|
| Components | etl, shipments table |
| Hubs or packages | Packages delivered since the format change |
| Downtime | None expected |
| Business | Delivered packages are shown as late, so on-time reports are wrong |

## How to check that it worked

1. ETL logs no more skipped delivery scans
2. New deliveries get a delivered_ts
3. on_time_rate returns to its usual level

## How to undo it (rollback)

1. Go back to the previous ETL query
2. Restore delivered_ts for the changed shipments from a backup

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Return the generator to the old format | Other systems may already rely on format v3 |
| Correct only the affected shipments | New deliveries would still be skipped |

## Human decisions

None yet.

---

Model: gemini-3.5-flash-lite. Tool calls: 12. Tokens in: 57315. Tokens out: 1978.

Full reasoning trace: eval/samples/schema_change-2/INC-ALT-20261224-080953
