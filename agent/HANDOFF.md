# Agent handoff

Owns `agent/` and `prompts/`. The agent takes one alert, investigates with read-only tools, and writes a verified diagnosis.

## Run it

From the repo root, with Python 3.11:

```bash
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r agent/requirements.txt
```

Add the lines from `agent/env.example` to `.env` at the repo root and fill in the API key. Then:

```bash
python -m pytest agent/tests -q                                      # free, no key needed
python -m agent.run --alert agent/examples/alert_stub.json --stub    # uses the real API, fake tools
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

**If the module is `tools/registry.py`, change no code. Leave out `--stub`:**

```bash
python -m agent.run --alert path/to/alert.json
```

If the module has another name, change this one line in `agent/run.py`:

```python
REAL_TOOLS_MODULE = "tools.registry"
```

The module must have these four functions, callable with keyword arguments of exactly these names:

```python
run_sql(query)
read_logs(service, start_ts, end_ts, level=None)
get_metric(name, start_ts, end_ts)
get_deploy_history(start_ts, end_ts)
```

- Each may return the raw list or the contract envelope `{evidence_id, tool, args, result}`. Both work. The agent uses the tool's evidence ID, unless it is missing or repeated.
- Raise an exception on failure, or return `{"error": "..."}` as the result. The agent records it and carries on.
- The tools must mask secrets and personal data. The agent only redacts credentials in exception text.
- Never add `platform/__init__.py`. It hides Python's own `platform` module. The agent stops with a clear message if it finds one.

Check each real tool before spending API money:

```bash
python -c "from tools.registry import get_metric; print(get_metric(name='on_time_rate', start_ts='2026-12-23T08:00:00Z', end_ts='2026-12-23T09:00:00Z'))"
```

## How it works

| File | Job |
|---|---|
| `run.py` | Command line, setup, output files |
| `loop.py` | Phase order, 15-call budget, stopping rules |
| `toolbox.py` | Calls tools, stores evidence, shortens long results |
| `verifier.py` | Plain-code check of the diagnosis |
| `llm.py` | Anthropic API client |
| `recorder.py`, `report.py` | Trace, usage and report |
| `contract.py` | Tool schemas; reads failure classes from the prompt |
| `../prompts/system.md` | Role, method, rules, failure-class checklist |
| `../prompts/kickoff.md` | First message, which carries the alert |

- To add or rename a failure class, edit only the checklist in `prompts/system.md`. Code picks it up.
- `prompt_version` in `usage.json` is a hash of both prompts, so each result can be traced to its prompt.
- The verifier rejects any claim citing an ID that does not exist or a tool call that failed. The agent gets two chances to correct it.
- The result is inconclusive if confidence is below 0.5, the root cause or a causal step has no valid evidence, or the labels contradict each other. Confidence is then capped at 0.49, `root_cause` starts with "INCONCLUSIVE", and `missing_evidence` is filled.

## Details other parts need

The contract does not define what is inside two lists. The agent writes:

- `causal_chain`: `[{"claim": "...", "evidence_ids": ["E3"]}]`
- `timeline`: `[{"ts": "...Z", "event": "...", "evidence_ids": ["E3"]}]`

`failure_class` is one of: `pipeline_failure`, `schema_change`, `sql_transformation_error`, `cloud_config_issue`, `auth_connectivity`, `infra_config_change`, `api_failure_rate_limit`, `data_quality`, `application_code_defect`, `business_event`, `false_alarm`, `unknown`. Ground truth in `eval/` must use the same names.

`severity` is one of: `none`, `low`, `medium`, `high`, `critical`.

## Known issues

1. **Not yet run against the live API.** It was tested with the real Anthropic SDK against a local fake API. How well the model diagnoses is unmeasured until someone runs the stub command above with a key.
2. **The verifier checks that evidence exists, not that it proves the claim.** A real ID attached to the wrong claim passes. Read `report.md` before demoing.
3. **The 15-call limit counts data tool calls.** Recording steps (detection, hypotheses, submission) are not counted, but they appear in the trace.
4. **"Missing evidence" does not alone make a result inconclusive.** The agent may list a nice-to-have and still be supported if its claims have evidence.
5. **Alert text is not masked.** It goes to the model and trace as it is, so the alert producer must not put secrets in it.
6. **Long tool results are shortened** to about 16,000 characters, keeping the start and end. The model is told when this happens.
7. **Stub SQL runs on DuckDB.** Some PostgreSQL functions, such as `to_char`, fail there but work on the real database.
8. **Model settings:** current Claude models reject `temperature`, forced tool choice, and edits to earlier messages. Do not add these to `llm.py` or `loop.py`.
