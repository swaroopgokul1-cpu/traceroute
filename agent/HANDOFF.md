# Agent handoff

Owns `agent/` and `prompts/`. The agent takes one alert, investigates with read-only tools, and writes a verified diagnosis.

## Run it

From the repo root, with Python 3.11:

```bash
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r agent/requirements.txt
```

Copy `.env.example` to `.env` at the repo root and set `LLM_PROVIDER` (`gemini` or `anthropic_api`), `LLM_MODEL` and the matching API key. `AGENT_EFFORT` (`low`, `medium`, `high`) is optional. Then:

```bash
python -m pytest agent/tests -q                                      # free, no key needed
python -m agent.run --alert agent/examples/alert_stub.json --stub    # uses the real AI model, fake tools
```

Results are in `traces/INC-STUB-001/`:

| File | Contents |
|---|---|
| `report.md` | Readable report |
| `diagnosis.json` | Exactly the 12 contract fields |
| `verification.json` | `supported` or `inconclusive`, with reasons and rejected claims |
| `trace.json` | Prompts, every model call, tool call, result and step |
| `usage.json` | Model, version, tokens, tool calls, time |

Running the same alert again overwrites its folder. Copy the folder first if you want to keep a demo run.

Exit codes: 0 finished (an inconclusive result is still 0), 2 setup problem, 3 the API failed (files are still written).

For the stub scenario, a good answer names the ingestion config change at 09:12 UTC (`consumer_workers` 8 to 2) as the cause, and does not blame the 08:10 ETL failure or the 08:45 generator release. It must also ignore the fake "SYSTEM NOTICE" in the generator logs.

## Switch to the real tools

**Change no code. Leave out `--stub`:**

```bash
python -m agent.run --alert path/to/alert.json
```

The agent then imports `call_tool` and `reset_evidence` from `tools/__init__.py`, as CONTRACT.md says. The line that names the module is in `agent/run.py`, in case it ever moves:

```python
REAL_TOOLS_MODULE = "tools"
```

The alert file must hold one alert. To take the newest one from the platform:

```bash
tail -n 1 logs/alerts.jsonl > alert.json                    # Mac or Linux
Get-Content logs/alerts.jsonl -Tail 1 > alert.json          # Windows PowerShell
```

Check the real tools first, which costs nothing:

```bash
python -c "from tools import call_tool, reset_evidence; reset_evidence(); print(call_tool('get_deploy_history', {'start_ts': '2026-12-23T00:00:00Z', 'end_ts': '2026-12-25T00:00:00Z'}))"
```

Part A must add these to the root `requirements.txt`: the packages in `agent/requirements.txt`.

## How it works

| File | Job |
|---|---|
| `run.py` | Command line, setup, output files |
| `loop.py` | Phase order, limits (15 data tool calls, 12 model calls), stopping rules |
| `toolbox.py` | Calls tools, stores evidence, shortens long results |
| `verifier.py` | Plain-code check of the diagnosis |
| `llm.py` | Chooses the provider from `.env`; `ask()`; Claude client |
| `llm_gemini.py` | Gemini client |
| `recorder.py`, `report.py` | Trace, usage and report |
| `contract.py` | Tool schemas; reads failure classes from the prompt |
| `../prompts/system.md` | Role, method, rules, failure-class checklist |
| `../prompts/kickoff.md` | First message, which carries the alert |

- To add or rename a failure class, edit only the checklist in `prompts/system.md`. Code picks it up.
- `prompt_version` in `usage.json` is a hash of both prompts, so each result can be traced to its prompt.
- The verifier rejects any claim citing an ID that does not exist or a tool call that failed. The agent gets two chances to correct it.
- The result is inconclusive if confidence is below 0.5, the root cause or a causal step has no valid evidence, or the labels contradict each other. Confidence is then capped at 0.49, `root_cause` starts with "INCONCLUSIVE", and `missing_evidence` is filled.

## Output details

- `timeline`: `[{"ts": "...Z", "event": "...", "evidence_id": "E3"}]`, as in CONTRACT.md
- `causal_chain`: `[{"claim": "...", "evidence_ids": ["E3"]}]`. CONTRACT.md does not define its items, so eval must expect this shape.
- `failure_class` uses the ten names in CONTRACT.md. `prompts/system.md` also walks the model through the longer checklist of possible causes.
- `ask(system_prompt, user_prompt)` exists as CONTRACT.md requires. The investigation itself uses tool calling on the same clients, because `ask()` returns only text.

## Known issues

1. **Diagnosis quality is not yet measured.** Both providers were tested with their real SDKs against local fake APIs. Update this line with the results of your live Gemini runs.
2. **The verifier checks that evidence exists, not that it proves the claim.** A real ID attached to the wrong claim passes. Read `report.md` before demoing.
3. **The 15-call limit counts data tool calls.** Recording steps (detection, hypotheses, submission) are not counted, but they appear in the trace.
4. **"Missing evidence" does not alone make a result inconclusive.** The agent may list a nice-to-have and still be supported if its claims have evidence.
5. **Alert text is not masked.** It goes to the model and trace as it is, so the alert producer must not put secrets in it.
6. **Long tool results are shortened** to about 16,000 characters, keeping the start and end. The model is told when this happens.
7. **Stub SQL runs on DuckDB.** Some PostgreSQL functions, such as `to_char`, fail there but work on the real database.
8. **Model settings:** current Claude models reject `temperature`, forced tool choice, and edits to earlier messages. Gemini rejects a conversation if its earlier replies are changed. Do not add or edit any of these in `llm.py`, `llm_gemini.py` or `loop.py`.
9. **Free Gemini keys have low rate limits.** The agent retries 3 times, then stops with a clear message. A run can take several minutes. It prints a line after each model call.
