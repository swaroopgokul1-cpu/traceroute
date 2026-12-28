# Dashboard handoff

Owner: Hrithik. Branch: `feature/approval-ui`.

A Streamlit page for reviewing incidents and running the live demo.

## Run it

From the repo root. On Mac, use `.venv/bin/python` instead of `.venv\Scripts\python`.

```
.venv\Scripts\python -m pip install -r requirements.txt -r dashboard/requirements.txt
.venv\Scripts\python -m approval.samples.load
.venv\Scripts\python -m dashboard
```

It opens <http://localhost:8501>. Reviewing the samples needs no Docker and no AI key.

## Live demo

Needs Docker, a running platform (`docker compose up -d`) and an AI key in `.env`.

1. **Inject random incident**, then wait 2 to 8 minutes for the alert.
2. **Run agent**, and watch its steps appear.
3. **Review and decide**.
4. **Repair practice system** before injecting again.

Inject before the presentation starts, so the alert is ready. If something fails, use the samples.

## Files

| File | What it does |
|---|---|
| `app.py` | The incident list and the incident page |
| `decision.py` | Approve, Reject and Send back |
| `demo.py`, `lab.py` | The live demo panel and the jobs behind its buttons |
| `data.py` | Reads packages and traces |
| `test_decision.py`, `test_lab.py` | Tests: `.venv\Scripts\python -m pytest dashboard -v` |
| `server.py`, `index.html` | The Level 1 page, kept as a backup: `python -m dashboard.server` |

## Safety

- The demo buttons act only on the practice platform. The agent and its tools cannot use them.
- The page never shows which fault was injected.
- Text from logs and the AI is shown as plain text, so it cannot add links or pictures.
- A click in an old browser tab cannot approve a newer version.
- The page is open only to this computer.

## Not finished

- **STUB in `lab.py`** (`investigate()`): the Level 1 agent does not make packages, so the
  dashboard does it. It is skipped once Jai's agent makes its own. Delete it after that merge.
- Until then, live incidents say "The agent has not suggested a fix".
- The demo flow was tested on the real platform with a pretend agent. A full run with the real AI
  still has to be confirmed.

## Needed from Gokul

- `requirements.txt`: add `-r dashboard/requirements.txt`
- `make dashboard`: run `$(PY) -m dashboard`
- `make test`: include `approval` and `dashboard`
