# Approval package: INC-ALT-20261224-082822

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** APPROVED: for a human to apply manually. Nothing was changed by the agent.

Version 2, created 2026-12-28T11:51:35Z

## Summary

SAMPLE: set the label read attempts back from 500 to 3, so one unreadable label cannot hold up the queue.

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: config_change, severity medium |
| Where | ingestion |
| When it began | 2026-12-24T08:26:25Z |
| Why | A configuration change increased label read retry attempts from 3 to 500, causing the ingestion service to block and queue scans for an extended period when encountering an unreadable label. |
| Confidence in the diagnosis | 90% |

**From cause to symptom:**

1. A config change was deployed at 2026-12-24T08:25:57Z increasing label retry attempts from 3 to 500. (E7)
2. When an unreadable label was encountered at 2026-12-24T08:26:25Z, the ingestion service retried 500 times with a 10-second backoff. (E4)
3. This caused incoming scans to queue up behind the retrying scan, resulting in an ingestion lag spike of over 100 seconds. (E3, E4)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E3 | run_sql | 29 rows. Last: min=2026-12-24T08:28:00Z, count=3, lag_95=119.63059 |
| E4 | read_logs | ingestion log: 92 lines, 63 warnings or errors. Example: Label PKG-00?#7862 from hub BLR-02 unreadable, attempt 13 of 500, retrying in 10s. 317 scans waiting, oldest 124s |
| E7 | get_deploy_history | 2 rows. Last: ts=2026-12-24T08:25:57Z, service=ingestion, commit=3ce9d60, author=Vikram S, message=Try harder to read damaged labels, config_change={'label_attempts': {'from': 3, 'to': 500}} |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 88%

**Step 1: Restore the earlier retry setting**

Target: ingestion. Type of change: config.

```text
Label read attempts
- 500
+ 3
```

**Step 2: Watch the queue until it is empty**

Target: ingestion. Type of change: ops.

```text
Check that ingestion_lag_seconds falls back to a few seconds.
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| Labels that need more than 3 attempts are set aside | medium | Count the labels set aside during the first hour |
| The waiting scans arrive together and load the database | low | Watch the ETL run time while the queue empties |

## Impact

| Area | Expected impact |
|---|---|
| Components | ingestion, etl |
| Hubs or packages | All scans waiting behind the unreadable label |
| Downtime | None expected. The queue is already delayed |
| Business | Tracking updates reach customers late |

## How to check that it worked

1. ingestion_lag_seconds returns to a few seconds
2. No scan stays queued for more than a minute
3. The next unreadable label is set aside after 3 attempts

## How to undo it (rollback)

1. Set the attempts back to 500 if good labels are being set aside
2. Restart ingestion and check that new scans arrive

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Lower the 10-second wait between attempts | One label could still block the queue for a long time |
| Remove the unreadable label by hand | The next unreadable label would block the queue again |

## Human decisions

| Time (UTC) | Reviewer | Decision | Comment |
|---|---|---|---|
| 2026-12-28T11:51:35Z | Sample Reviewer | send_back | Please add how we would undo this change. |
| 2026-12-28T11:51:35Z | Sample Reviewer | approve | The rollback is clear now. |

---

Model: gemini-3.5-flash-lite. Tool calls: 9. Tokens in: 60313. Tokens out: 1609.

Full reasoning trace: eval/samples/stuck_ingestion-2/INC-ALT-20261224-082822
