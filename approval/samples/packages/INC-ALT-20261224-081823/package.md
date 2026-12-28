# Approval package: INC-ALT-20261224-081823

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** PENDING: waiting for a human decision

Version 1, created 2026-12-28T11:51:35Z

## Summary

SAMPLE: roll back ETL commit f4ca9e2, which reads a column that does not exist, then let the next ETL run update the waiting shipments.

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: code_regression, severity medium |
| Where | etl |
| When it began | 2026-12-24T08:17:03Z |
| Why | A code regression introduced in commit f4ca9e2 for the ETL service attempted to query a non-existent column 'scan_ts', causing ETL runs to fail. |
| Confidence in the diagnosis | 95% |

**From cause to symptom:**

1. A code deploy (f4ca9e2) was released at 2026-12-24T08:16:43Z referencing a non-existent column 'e.scan_ts' in the update query. (E9)
2. Subsequent ETL runs (starting at 2026-12-24T08:17:03Z) failed with the error 'column e.scan_ts does not exist'. (E5, E7)
3. Table schema verification confirms 'scan_ts' does not exist in scan_events. (E13)
4. This caused 3 ETL run failures in 5 minutes, triggering the alert. (E1, E5)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E1 | get_metric | etl_error_count: 51 points, lowest 0, highest 0, last 0 |
| E5 | run_sql | 10 rows. Failed one: run_id=8645, started_ts=2026-12-24T08:18:03.241657Z, finished_ts=2026-12-24T08:18:03.244321Z, status=failed, rows_processed=0, error=column e.scan_ts does not exist |
| E7 | read_logs | etl log: 3 lines, 3 warnings or errors. Example: Run 8645 failed: column e.scan_ts does not exist |
| E9 | get_deploy_history | 2 rows. Last: ts=2026-12-24T08:16:43Z, service=etl, commit=f4ca9e2, author=Vikram S, message=Use new scan time column in shipment update, config_change=None |
| E13 | run_sql | 6 rows. Last: column_name=event_type, data_type=text |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 90%

**Step 1: Roll back the ETL service to the version before f4ca9e2**

Target: etl. Type of change: code.

```text
In the shipment update query, use the existing column again:
- e.scan_ts
+ e.event_ts
```

**Step 2: Watch the next three ETL runs**

Target: etl. Type of change: ops.

```text
Check that new rows in etl_runs have status = success.
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| The rollback also removes other changes in the same release | low | Read the full commit before rolling back |
| The first run after the fix has more rows than usual | medium | Watch how long that run takes |

## Impact

| Area | Expected impact |
|---|---|
| Components | etl, shipments table |
| Hubs or packages | All hubs: every shipment waiting for a delivery update |
| Downtime | None expected. ETL is already failing |
| Business | Delivery status and ETAs stay out of date until ETL works again |

## How to check that it worked

1. The next three ETL runs finish with status success
2. etl_error_count returns to 0
3. on_time_rate returns to its usual level

## How to undo it (rollback)

1. Deploy the current version again if the rollback makes things worse
2. Compare etl_runs before and after to confirm the state

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Add a scan_ts column to scan_events | Changes a shared table to suit one faulty query |
| Wait for the next planned release | Shipments would stay out of date until then |

## Human decisions

None yet.

---

Model: gemini-3.5-flash-lite. Tool calls: 13. Tokens in: 176162. Tokens out: 2412.

Full reasoning trace: eval/samples/bad_sql_in_etl-2/INC-ALT-20261224-081823
