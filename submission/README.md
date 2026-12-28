# Real runs

Four incidents that a person reviewed, from the live platform on 28 December 2026. In each folder:

- `approval/package.md`: what a person reads before deciding. `package.json` has the same content
- `trace/report.md`: the readable report
- `trace/trace.json`: the full reasoning trace, with every prompt, AI call and lookup
- `trace/usage.json`: model, prompt versions, tokens and tool calls

| Incident | What was really broken | What it shows |
|---|---|---|
| [`INC-ALT-20261228-114914`](INC-ALT-20261228-114914/) | An etl release with a broken query | A person sent the first plan back. The agent compared two options, changed its plan, and version 2 was approved. Version 1 is in `approval/versions/` |
| [`INC-ALT-20261228-120533`](INC-ALT-20261228-120533/) | An etl release that saved times 5.5 hours late | A fault with no errors in any log |
| [`INC-ALT-20261228-122556`](INC-ALT-20261228-122556/) | A bad ingestion setting | A secret incident, chosen at random |
| [`INC-ALT-20261228-134434`](INC-ALT-20261228-134434/) | An etl release that saved times 5.5 hours late | **A miss.** The agent called it a false alarm, and it was approved before anyone checked the true answer |

The first three causes were right. The plans in the first two suggest re-applying the faulty release as an undo step, which is wrong. We improved the agent after each of these problems, so all four runs used earlier versions of it.

## Final evaluation

[`evaluation/`](evaluation/) has the reasoning traces of the final agent on all 12 kinds of fault, `run-01` to `run-12`. The scores are in [`eval/results.md`](../eval/results.md): 11 of 12 detected, and 9 of 12 fully right.

These runs used up to 12 AI calls each. See [`USAGE_DECLARATION.md`](USAGE_DECLARATION.md).
