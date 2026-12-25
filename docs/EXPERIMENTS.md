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
- **Result (25 December 2026, code `df9b318`): the prediction was wrong.** The plain LLM found as many cases as
  SiliconScout in 2 of 3 runs.

  | Run | Plain LLM | SiliconScout | Swaps, plain LLM | Swaps, SiliconScout |
  |---|---|---|---|---|
  | a1 | 5 of 15 | 8 of 15 | 4 of 5 | 5 of 5 |
  | a2 | 5 of 15 | 5 of 15 | 4 of 5 | 4 of 5 |
  | a3 | 5 of 15 | 5 of 15 | 4 of 5 | 5 of 5 |

- **What we saw:**
  - The plain LLM was steady: the same five cases in every run. In case02 it named the healthy USB PHY next to the
    broken one, each time.
  - SiliconScout varied. In 3 of its 15 learning tasks it wrote no rule, and the a2 rule from case07 was unfinished.
  - Its two hits on case13 are weak. Both rules contain the regulator name from `teach` case12, and the board in case13
    uses the same name. That is remembering a name, not learning a cause.
  - Neither found the wrong rail, a missing supply, or a wrong voltage other than case13.
- **What it does not show:** that the two are equally good. 3 runs and 15 cases are too few for that.
- **Requests:** 177 answered, and 2 that failed with an overload error and were repeated.
