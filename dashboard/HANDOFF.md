# Dashboard handoff

Owner: Hrithik. Branch: `feature/approval-ui`.

A Streamlit page for reviewing incidents and running the live demo.

The switch at the top changes between two views of the same data. **Simple** uses plain words and
hides the detail. **Technical** shows the class, confidence, causal chain, hypotheses, evidence and
raw JSON. The choice is kept in the address (`?view=technical`), so a link opens in the same view.

## Run it

From the repo root. On Mac, use `.venv/bin/python` instead of `.venv\Scripts\python`.

```
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m approval.samples.load
.venv\Scripts\python -m dashboard
```

It opens <http://localhost:8501>. Reviewing the samples needs no Docker and no AI key.

## Live demo

Needs Docker, a running platform (`docker compose up -d`) and an AI key in `.env`.

1. **Inject random incident**, then wait 2 to 8 minutes for the alert.
2. **Run agent**, and watch its steps appear.
3. **Review and decide**. Send back runs the agent again with your comment.
4. **Repair practice system** before injecting again.

Inject before the presentation starts, so the alert is ready. If something fails, use the samples.

## Files

| File | What it does |
|---|---|
| `app.py` | The home page and the incident page |
| `fonts/` | Instrument Sans (SIL Open Font License), so the page looks the same without internet |
| `ui.py` | Colours, plain-language names for failure types and services, and the tracking line |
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

## Known limits

- Injecting, waiting for the alert and running the agent can take over 10 minutes.
- Do not refresh the page while "Send back" is working. Closing the terminal stops the dashboard.
- Use "Send back" only on live incidents. The samples are from 24 December, so the agent would not
  find their data on the platform any more.
