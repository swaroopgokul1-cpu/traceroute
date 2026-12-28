# Approval package: INC-ALT-20261228-122556

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** PENDING: waiting for a human decision

Version 1, created 2026-12-28T12:26:32Z

## Summary

Revert ingestion label_attempts configuration from 1000 back to 3 to eliminate retry backlogs on unreadable labels.

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: config_change, severity medium |
| Where | ingestion |
| When it began | 2026-12-28T12:21:46Z |
| Why | An ingestion configuration change (commit 9f85209) increased label_attempts from 3 to 1000, causing ingestion to pause and retry unreadable package labels up to 1000 times rather than quarantining them promptly, leading to queued scans and a spike in ingestion lag. |
| Confidence in the diagnosis | 95% |

**From cause to symptom:**

1. A config change deployed at 2026-12-28T12:21:46Z changed ingestion label_attempts from 3 to 1000. (E8, E9)
2. When encountering unreadable labels, ingestion retries them up to 1000 times with a 10-second pause between attempts instead of moving them to quarantine after 3 attempts. (E6, E9, E11)
3. This blocks the processing queue, causing scans to wait and increasing ingestion lag up to over 100 seconds. (E2, E5, E11)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E2 | get_metric | ingestion_lag_seconds: 17 points, lowest 3.28, highest 3.44, last 3.44 |
| E5 | run_sql | 10 rows. Last: lag_sec=21.887934 |
| E6 | read_logs | ingestion log: 30 lines, 22 warnings or errors. Example: Label PKG-0009?#18 from hub BLR-02 unreadable, attempt 12 of 1000, retrying in 10s. 230 scans waiting, oldest 112s |
| E8 | get_deploy_history | 3 rows. Last: ts=2026-12-28T12:21:46Z, service=ingestion, commit=9f85209, author=Vikram S, message=Try harder to read damaged labels, config_change={'label_attempts': {'from': 3, 'to': 1000}} |
| E9 | read_config | {"service": "ingestion", "description": "Takes waiting scans in order, checks the label and saves them", "poll_every_seconds": 2, "batch_size": 2000, "label_attempts": 1000, "retry_pause_seconds": 10, "unreadable_labe... |
| E11 | read_logs | ingestion log: 15 lines, 15 warnings or errors. Example: Label PKG-0009?#18 from hub BLR-02 unreadable, attempt 14 of 1000, retrying in 10s. 283 scans waiting, oldest 132s |
| E12 | get_service_health | {"error_rate": null, "last_success_ts": "2026-12-28T12:26:24.089310Z", "latency_ms": null} |
| E13 | run_sql | 1 row. Last: count=12 |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 95%

**Step 1: Revert label_attempts setting back to 3 to prevent excessive retries on unreadable labels.**

Target: ingestion. Type of change: config.

```text
label_attempts: 1000 -> 3
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Config change might not be picked up immediately without a service reload. | low | Verify service configuration and restart if necessary to apply changes. |

## Impact

| Area | Expected impact |
|---|---|
| Components | ingestion, scan_events |
| Hubs or packages | 12 unique packages affected by delayed ingestion during the incident window (E13) |
| Downtime | none |
| Business | Restores normal ingestion latency (~3s) and prevents queue backups caused by excessive retries on unreadable labels. |

## How to check that it worked

1. Check ingestion_lag_seconds metric and ensure it returns to the baseline of ~3 seconds. Check ingestion service logs to confirm unreadable labels are moved to quarantine after 3 attempts rather than retrying up to 1000 times. Wait 5 minutes after applying the change. For data completeness, verify via SQL query that all 12 affected packages have successfully completed ingestion without duplicate or missing scan events when compared against generator output logs.

## How to undo it (rollback)

1. If ingestion lag remains high after reverting, verify the configuration file syntax and restart the ingestion service. If issues persist, check database load.

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Keep label_attempts at 1000 to try harder on damaged labels | Causes severe queue blocking and unacceptable ingestion lag for all subsequent scans. |
| Increase poll frequency of ingestion service | Does not solve the root cause, which is the long retry pause and high attempt limit blocking the queue on unreadable labels. |

## Human decisions

None yet.

---

Model: gemini-3.5-flash-lite. Tool calls: 13. Tokens in: 163769. Tokens out: 3447.

Full reasoning trace: traces/INC-ALT-20261228-122556
