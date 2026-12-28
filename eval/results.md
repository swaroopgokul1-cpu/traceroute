# Evaluation results

2 incidents. The agent was given only the alert, and the true answer was opened afterwards. Runs that did not finish count as wrong.

| Measure | Result |
|---|---|
| Detection accuracy (real incident or false alarm) | 2 of 2 (100%) |
| - real incidents recognised | 1 of 1 (100%) |
| - false alarms recognised | 1 of 1 (100%) |
| Diagnosis accuracy (also the right type and component) | 1 of 2 (50%) |
| Start time within 10 minutes | 1 of 1 (100%) |
| Claims with evidence | 13 of 13 (100%) |
| Recommendations with risks, impact, validation and rollback | 2 of 2 (100%) |
| Average confidence when right | 0.95 |
| Average confidence when wrong | 0.90 |
| Average time | 96 seconds |
| Average tokens | 185,514 in, 2,690 out |
| Average tool calls | 12.5 |
| Runs that did not finish | 0 |

## Every run

| Run | Fault | Detected | Diagnosed | Wrong | True type | Given type | Confidence | Evidence | Plan is missing | Seconds | Tokens | Tools |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| run-01 | false_alarm | yes | yes | none | false_alarm | false_alarm | 0.95 | 7/7 | nothing | 111 | 130,033 | 12 |
| run-02 | real_hub_outage | yes | NO | component | infrastructure | infrastructure | 0.90 | 6/6 | nothing | 81 | 246,375 | 13 |

## What it got wrong

- **run-02** (real_hub_outage)
  - True cause: hub BOM-04 went offline: mains power lost, backup batteries at 9%
  - Agent said: A localized power outage and scanner gateway connection timeout at hub BOM-04 affected database connection/generator reporting, causing a drop in scan volume.

## How it is measured

- **Detected:** the agent was right about whether it is a real incident.
- **Diagnosed:** detected, and the failure type and the component are right too.
- **Fair alternatives:** a hub outage may be called `infrastructure` or `upstream_source`, and `schema_change` may be called `data_quality` or `config_change`. All others need the exact type.
- **Claims:** the root cause, each step of the causal chain and each timeline event. A claim has evidence if every ID it cites came from a tool call that worked. This shows that the evidence exists, not that the claim is true.
- **Model:** gemini-3.5-flash-lite, prompts 054cda609b97; gemini-3.5-flash-lite, prompts 0cae1435a22e
