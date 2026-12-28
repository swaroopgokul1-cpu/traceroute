# Approval package: INC-ALT-20261228-114914

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** APPROVED: for a human to apply manually. Nothing was changed by the agent.

Version 2, created 2026-12-28T11:53:14Z

## Summary

Roll back ETL commit b6cc131 immediately to restore successful ETL runs, which is faster and safer than patching the bug forward. Answer to the reviewer: I compared rolling back the release versus patching the code directly. Rolling back commit b6cc131 is significantly faster and safer because it immediately reverts the service to the exact last known good state without requiring new code changes or additional testing cycles \[E3, E4\]. We check that the data and ETL runs are correct afterwards by monitoring etl_runs and etl_error_count metrics for 5 minutes \[E2\] and verifying that log lines report 'Run finished' successfully \[E4\].

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: code_regression, severity medium |
| Where | etl |
| When it began | 2026-12-28T11:47:54Z |
| Why | A code regression in ETL service commit b6cc131 (\\"Set a default for undelivered shipments\\") assigned the string literal \\"pending\\" to a timestamp column instead of null or a valid timestamp, causing database type casting errors and failing ETL runs. |
| Confidence in the diagnosis | 95% |

**From cause to symptom:**

1. Ingestion and upstream components are healthy while ETL service encounters failures immediately following commit b6cc131. (E3, E4, E6)
2. ETL deployment (commit b6cc131) introduced a code regression assigning string literal 'pending' to a timestamp column. (E3, E4)
3. PostgreSQL rejected the insertion with 'invalid input syntax for type timestamp with time zone: \\"pending\\"'. (E4)
4. ETL runs failed repeatedly, causing the etl_error_count alert. (E2, E4)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E2 | get_metric | etl_error_count: 10 points, lowest 0, highest 5, last 5 |
| E3 | get_deploy_history | 1 row. Last: ts=2026-12-28T11:47:34Z, service=etl, commit=b6cc131, author=Vikram S, message=Set a default for undelivered shipments, config_change=None |
| E4 | read_logs | etl log: 25 lines, 10 warnings or errors. Example: Run 8652 failed: invalid input syntax for type timestamp with time zone: "pending" |
| E5 | read_config | {"service": "etl", "description": "Turns scans into expected and actual delivery times", "run_every_seconds": 30, "lock_timeout_seconds": 5, "eta_minutes_after_out_for_delivery": 40, "timezone": "UTC", "database": {"h... |
| E6 | get_service_health | {"error_rate": 0.0098, "last_success_ts": "2026-12-28T11:53:07.527085Z", "latency_ms": 3374.2} |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 95%

**Step 1: Roll back the faulty ETL deployment (commit b6cc131) to restore the last known stable state and stop ETL run failures.**

Target: etl. Type of change: code.

```text
git revert b6cc131
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Reverting the commit could temporarily remove the intended default feature if needed, but stability and correctness take precedence. | low | Ensure git revert is tested or cleanly applied; monitor logs immediately after deployment. |

## Impact

| Area | Expected impact |
|---|---|
| Components | etl, shipments table |
| Hubs or packages | not measured |
| Downtime | none |
| Business | Restores ETL run success and ensures accurate tracking and shipment status updates. |

## How to check that it worked

1. Monitor etl_runs status and etl_error_count metric for 5 minutes (based on ETL 30-second run interval) to ensure runs return 'success' with 0 error count.

## How to undo it (rollback)

1. If rolling back introduces unexpected side effects or fails to resolve the errors, re-apply commit b6cc131 and proceed with a targeted code patch.

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Fix the code directly by editing the commit instead of rolling back | Rolling back commit b6cc131 first is faster, safer, and immediately restores service stability by reverting to the last known good state, whereas writing and deploying a new code patch introduces additional risk of syntax or regression bugs. |

## Human decisions

| Time (UTC) | Reviewer | Decision | Comment |
|---|---|---|---|
| 2026-12-28T11:52:20Z | Gokul | send_back | Would it be faster and safer to roll back the release first? Please compare both options and explain how we check that the data is correct afterwards. |
| 2026-12-28T11:54:01Z | Gokul | approve | none |

---

Model: gemini-3.5-flash-lite. Tool calls: 6. Tokens in: 96918. Tokens out: 2826.

Full reasoning trace: traces/INC-ALT-20261228-114914
