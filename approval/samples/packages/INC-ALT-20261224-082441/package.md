# Approval package: INC-ALT-20261224-082441

> **Advisor only: no changes are ever applied.** A human must review this and make any change by hand.

**Status:** REJECTED: closed

Version 1, created 2026-12-28T11:51:35Z

## Summary

SAMPLE: ask the DEL-03 site team to restore power, and send new packages through another hub until then.

## What, where and why

| Question | Answer |
|---|---|
| What | Real incident: infrastructure, severity medium |
| Where | hub DEL-03 |
| When it began | 2026-12-24T08:19:50Z |
| Why | Power loss and scanner gateway connectivity failure at hub DEL-03. |
| Confidence in the diagnosis | 90% |

**From cause to symptom:**

1. Power loss occurred at hub DEL-03 leading to scanner gateway timeout. (E6)
2. Generator stopped sending scans from hub DEL-03, reducing aggregate scan volume. (E1, E5, E6)

## Evidence

| ID | Tool | What it showed |
|---|---|---|
| E1 | get_metric | scan_volume: 28 points, lowest 793, highest 936, last 858 |
| E5 | run_sql | 25 rows. Last: m=2026-12-24T08:24:00Z, count=114 |
| E6 | read_logs | generator log: 92 lines, 8 warnings or errors. Example: Hub DEL-03 scanner gateway not reachable: connection timed out |
| E10 | run_sql | 10 rows. Last: hub_id=PNQ-07, count=293 |

## Recommended fix (text only, never executed)

Confidence in this recommendation: 80%

**Step 1: Call the DEL-03 duty manager about the power loss**

Target: hub DEL-03. Type of change: ops.

```text
Ask for the cause, the expected repair time, and how many packages are waiting.
```

**Step 2: Send new packages through another hub**

Target: hub DEL-03. Type of change: ops.

```text
Agree a temporary route with the operations team.
```

## Risks

| Risk | Likelihood | How to reduce it |
|---|---|---|
| The other hub receives more packages than it can handle | medium | Check its capacity first and move packages in small groups |
| Packages already inside DEL-03 stay there | high | Tell customer support which packages are waiting |

## Impact

| Area | Expected impact |
|---|---|
| Components | scanner gateway |
| Hubs or packages | DEL-03 |
| Downtime | Until power returns at the site |
| Business | Packages going through DEL-03 are delayed |

## How to check that it worked

1. Scans from DEL-03 start again
2. scan_volume returns to its usual level
3. Waiting packages get a new scan

## How to undo it (rollback)

1. Return to the normal route when DEL-03 is stable

## Alternatives considered

| Option | Why it was not chosen |
|---|---|
| Restart the scanner software | The site has no power, so this would not help |
| Wait without changing the route | More packages would get stuck at the hub |

## Human decisions

| Time (UTC) | Reviewer | Decision | Comment |
|---|---|---|---|
| 2026-12-28T11:51:35Z | Sample Reviewer | reject | The site team has already restored the power. |

---

Model: gemini-3.5-flash-lite. Tool calls: 10. Tokens in: 71811. Tokens out: 1292.

Full reasoning trace: eval/samples/real_hub_outage-2/INC-ALT-20261224-082441
