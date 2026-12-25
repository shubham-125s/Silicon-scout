# Experiments

Each entry is written and committed before the experiment runs. The result is added afterwards.

## 0. Runs that were not planned here

The five Gemini runs on case01 and the first scoring of 25 December 2026 ran before this file existed. No expected
result was written down for them, so they are exploration, not tests of a prediction. The README has their results.

Code problems were fixed between those runs, so they also changed more than one thing at a time.

## 1. Does SiliconScout find more than a plain LLM?

- **Question:** With the same model and the same five `teach` fixes, does SiliconScout find more of the 15 `test`
  mistakes than a plain LLM that reads the board file?
- **Systems:** the validator and the hand-written rule (already scored), a plain LLM, and SiliconScout.
- **Settings:** `gemini-3.5-flash-lite`, 10 replies per agent, the same commit for all runs. `learn` and `plain`, 3 runs
  each, named `a1`, `a2` and `a3`. The old case01 runs are not mixed in.
- **Expected:** SiliconScout finds more swapped supplies than the plain LLM, because the voltages are often in other
  files, which the plain LLM does not get. Both do badly on wrong rails and wrong voltages.
- **What would prove us wrong:** the plain LLM finds as many of the 15 as SiliconScout, or more, in at least 2 of 3 runs.
- **Limits known before the run:** 15 cases and 3 runs are few. Five of the cases are the same kind of swap. The plain
  LLM is scored more gently, because it does not have to stay silent on the fixed board. It gets one file only, which
  is part of what is compared.
- **Cost:** `plain` needs 15 requests per run. `learn` needs up to 50 per run, 10 for each `teach` case.
- **Result:** not run yet.
