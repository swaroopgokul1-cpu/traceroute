# Usage declaration

Team Dark Shadows, TraceRoute

## AI inside TraceRoute

| Item | Value |
|---|---|
| Provider and model | Google Gemini API, `gemini-3.5-flash-lite` |
| Temperature and seed | Not set, so the provider's defaults are used |
| Output limit | 20,000 tokens per call |
| Limits per incident | 12 AI calls and 15 lookups, plus a few extra lookups for required checks |
| Optional alternative | Claude API, with `LLM_PROVIDER=anthropic_api`. Not used in these runs |

Every run saves its model, prompt versions, tokens and tool calls in `usage.json`.

### The runs in this folder

| Run | AI calls | Tool calls | Tokens in | Tokens out | Time | Prompt version |
|---|---|---|---|---|---|---|
| `INC-ALT-20261228-114914`, version 1 | 8 | 10 | 95,202 | 3,021 | 54.6 s | `e48777f65b13` |
| `INC-ALT-20261228-114914`, version 2 (after send back) | 9 | 6 | 96,918 | 2,826 | 52.1 s | `e48777f65b13` |
| `INC-ALT-20261228-120533` | 10 | 16 | 216,144 | 3,063 | 27.4 s | `e48777f65b13` |
| `INC-ALT-20261228-122556` | 12 | 13 | 163,769 | 3,447 | 33.7 s | `da6272184237` |
| **Total** | **39** | **45** | **572,033** | **12,357** | **167.7 s** | |

### Prompts

[`system.md`](../prompts/system.md) (role, method and rules), [`kickoff.md`](../prompts/kickoff.md) (passes on the alert), [`recommend.md`](../prompts/recommend.md) (writing the plan) and [`rerun.md`](../prompts/rerun.md) (after a send back).

### Tools

`run_sql`, `read_logs`, `get_metric`, `get_deploy_history`, `read_config`, `get_dependency_map`, `get_service_health` and `search_past_incidents`. All are read-only.

## AI used to build TraceRoute

All four team members used **Claude** for design, code, tests, debugging and documentation. The team ran and tested the result.

## Data

All data is synthetic. No real customer or FedEx data is used. The passwords and keys in `platform/configs/` are fake and are there to test masking.

## Software

| Component | Version | Licence |
|---|---|---|
| Python | 3.11 | PSF |
| PostgreSQL | 16 | PostgreSQL |
| psycopg | 3.3.11 | LGPL-3.0 |
| PyYAML | 6 | MIT |
| google-genai | 3.12.0 | Apache-2.0 |
| anthropic | 2.25.0 | Apache-2.0 |
| streamlit | 1.69.0 | Apache-2.0 |
| sqlparse | 0.6.1 | BSD-3-Clause |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| duckdb (practice case only) | 2.0.1 | MIT |
| pytest (tests only) | 9.2.0 | MIT |
