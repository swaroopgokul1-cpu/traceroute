# Approval gate handoff

Owner: Hrithik. Branch: `feature/approval-ui`.

The agent's work ends when it saves an approval package with status `pending`. A person then
approves it, rejects it or sends it back. Nothing here ever applies a fix.

## Files

| File | What it does |
|---|---|
| `package.py` | `create()` saves `approvals/<incident_id>/package.json` and `package.md` |
| `decide.py` | Records a human decision |
| `rerun.py` | Runs the agent again after "send back" |
| `samples/` | Five sample packages, and ready-made copies in `samples/packages/` |
| `tests/` | Safety tests for the gate and contract tests for the samples |

## Run it

From the repo root. On Mac, use `.venv/bin/python` instead of `.venv\Scripts\python`.

```
.venv\Scripts\python -m approval.samples.load
.venv\Scripts\python -m approval.decide --incident INC-ALT-20261224-081823 --decision approve --reviewer Hrithik --comment "Looks right"
.venv\Scripts\python -m pytest approval -v
```

## For Jai

```python
from approval.package import create
create(incident_id, diagnosis, recommendation, trace_path, usage)
```

- Call it last, after `trace.json` and `usage.json` are saved. `trace_path` is the trace folder.
- Import only `create`. A safety test fails if `agent/` or `tools/` uses anything else from here.
- On a re-run, use the same `incident_id`. It becomes version + 1 and keeps the history.
- `rerun.py` uses the real agent as soon as `agent/run.py` accepts `--reviewer-comment` and
  `--previous`. Until then it uses a stub.

## Rules the tests prove

- A new package is always `pending`, whatever the agent sends.
- A decision needs a reviewer name, and names such as "agent" are refused.
- Nobody can decide on a version that has been replaced, or change a finished decision.
- A decision changes only the package files. Suggested commands are never run.
- Secrets are masked, and evidence the agent never retrieved is marked as unsupported.

## Not finished

- **STUB in `rerun.py`**: `_stub()` repeats the old answer without AI. Delete it after Jai's merge.
- Sending back with the real Level 2 agent has not been tested, because it is not merged yet.

## Known limits

- The reviewer types their own name. There is no login, so we do not check who they are.
- `approvals/` is not in Git. It holds results from this computer only.
- Sample recommendations and "Sample Reviewer" decisions are made up. The diagnoses are real
  Level 1 runs.
