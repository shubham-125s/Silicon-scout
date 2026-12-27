# Experiments

Each entry is written and committed before the experiment runs. The result is added afterwards.

| Experiment | Question | Outcome |
|---|---|---|
| [0](#0-runs-that-were-not-planned-here) | Early runs, not planned | Exploration only |
| [1](#1-does-siliconscout-find-more-than-a-plain-llm) | More finds than a plain LLM? | **No clear win.** Prediction wrong |
| [2](#2-does-refusing-name-only-rules-make-scout-learn-causes) | Better rules if name rules are refused? | Part A: 3 to 7 usable of 15. Part B not run |
| [3](#3-are-the-places-that-the-swap-rule-flags-in-current-linux-real-mistakes) | Are the 17 flagged places real? | All 17 likely. Not confirmed by a maintainer |
| [4](#4-can-the-team-take-a-flagged-place-to-a-checked-patch) | Can a team of agents go from a flagged place to a checked patch? | Yes in 2 of 3 runs (2 of 5 with earlier versions). A plain LLM found the edit 3 of 3 times, without evidence |
| [5](#5-does-a-deadline-in-code-make-scout-more-reliable) | Does a deadline in code make Scout more reliable? | Half done: 16 of 32 runs |
| [6](#6-does-the-deadline-help-on-a-second-model) | Does the deadline help on a second model? | Not shown: 4 of 8 against 3 of 8, and one run worse on other cases |
| [7](#7-does-scout-do-better-if-an-empty-rule-does-not-count) | Does Scout do better if an empty rule does not count? | No: 3 of 8, against 4 of 8 before |

## 0. Runs that were not planned here

The five Gemini runs on case01 and the first scoring of 25 December 2026 ran before this file existed. No expected
result was written down for them, so they are exploration, not tests of a prediction.

Code problems were fixed between those runs, so they also changed more than one thing at a time.

All on case01, 25 December 2026:

| Run | Model | Result |
|---|---|---|
| 1 | `gemini-3.8-flash` | Stopped after 3 replies by a step limit that was too low. Bug in this project, fixed. |
| 2 | `gemini-3.8-flash` | Stopped after 5 replies, Gemini was overloaded (503). No rule yet. |
| 3 | `gemini-3.8-flash` | Stopped after 9 replies at the free limit of 20 requests a day. No rule yet. Agents now know how many replies are left. |
| 4 | `gemini-3.5-flash-lite` | Finished. Scout wrote a rule. Its places are the same 17 that the hand-written rule finds. |
| 5 | `gemini-3.5-flash-lite` | Finished. The rule finds only 4 of the 17 places. The Investigator's verdict is backed by evidence. |

**Scout is not reliable yet.** In run 4 its first rule matched 27 places, and it then limited the rule to USB QMP PHYs,
which left the 17. In run 5 it required the exact label `usb_dp_qmpphy`, which most of the other boards do not use, so it
missed 13 places. The prompts and the graph changed a little between the runs, so they are not a clean comparison.

**The Investigator** had no evidence in run 4: 5 of its 6 queries returned nothing, because they asked for a regulator's
name and the graph only had labels. Regulators now have names, and a verdict must cite another place. In run 5 it called
`qcs8550-ayaneo-pocket-ds.dts:1730` a `likely_mistake` because `sm8550-hdk.dts:1704`, a board with the same chip, has the
same two regulators the other way round. Both lines were checked and are correct. It also said that boards do this
"consistently", which is wrong: of the 15 boards with this chip and block, 7 have the lower voltage on `vdda-phy` and 8
have the higher one.

What the runs do not show:

- The maintainer's reason in case01 names both voltages, so Scout turned an explanation into a general rule. It did not
  discover the voltages itself.
- The 17 places are candidates, not confirmed bugs.
- Two finished runs on one case are too few to say how often this works.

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

## 2. Does refusing name-only rules make Scout learn causes?

Planned on 25 December 2026. Nothing is built or run yet.

- **Question:** If `run_rule` refuses rules that depend on a name, does Scout write more usable rules, and do they find
  more mistakes on boards that nobody has looked at?
- **Why:** Experiment 1 made 15 rules (5 `teach` cases, 3 runs). Reading them gives this count:

  | Rule | Count |
  |---|---|
  | Depends on a name, label or path | 7 |
  | No rule at all | 3 |
  | Unfinished | 1 |
  | None of these problems | 4 |

- **The one change:** `run_rule` refuses a rule that compares the name, label, path or file of a board, block or regulator
  with fixed text. The error tells Scout to describe the cause instead. Supply names, chip names, `compatible` texts and
  voltages stay allowed. Prompts, model and the limit of 10 replies stay the same.
- **Not changed here:** Scout sometimes submits no rule. That is a second change, so it gets its own experiment 3.

### Part A: usable rules, on the `teach` cases only

- **Measure:** a rule is usable if it depends on no name, flags the `teach` board from before the fix, and stops flagging
  the fixed part afterwards.
- **Baseline:** the 15 saved rules of experiment 1, scored the same way first. It is at most 4 of 15, and needs no LLM.
- **Expected:** at least 7 of 15 usable. The gain should come from case01, case07 and case17. Case10 and case12 need a
  document that is not in Linux, so the honest outcome there may be no rule.
- **What would prove us wrong:** 6 or fewer of 15 are usable. Then refusing names mostly turns bad rules into no rules.

### Part B: new `test` cases

- **Why new ones:** the answers of the 15 old `test` cases were seen while the scoring was built. They can only be
  reported as a side result.
- **Cases:** at least 10 supply fixes that are not in the golden set and not from the same patch series, all merged
  before the Linux version we use. A script picks them by fixed conditions, written down before it runs. They are not
  opened while building. The owner checks them, and does not change Scout after seeing them.
- **Order:** build and commit the change, finish part A, freeze the code, then collect the cases.
- **Systems:** validator, hand-written rule, plain LLM (3 runs), old Scout (saved rules a1 to a3), new Scout (3 runs).
- **Expected:** new Scout finds more than old Scout, summed over 3 runs, but only by a little. Name rules rarely work on
  other boards, so removing them loses little and gains little.
- **What would prove us wrong:** the sum is the same or lower. Then the rules are cleaner but not more useful.
- **Also reported:** new Scout against the plain LLM, and how many other parts each system flags.

### Limits known before the run

- 15 rules and about 10 cases are few. A small difference can be chance.
- The new Scout runs on another day than the old one, and Google may have changed the model in between.
- The refusal can be avoided, for example by using a voltage that only one board has. Such rules are counted by hand.
- If fewer than 10 new cases exist, part B is reported as too small and gives no verdict.

**Cost:** part A up to 150 Gemini requests (3 runs, 5 cases, 10 replies). Part B needs 3 requests per new case for the
plain LLM, and none for Scout, because it scores the rules from part A. With 10 cases that is up to 180, plus retries.

**Needed first:** Linux history, in a new folder. `D:\linux` has only one commit and stays unchanged.

### Baseline, measured before the new runs (25 December 2026, no LLM)

`python -m siliconscout.evaluate rules ../linux` on the 15 saved rules of experiment 1:

| Verdict | Count |
|---|---|
| usable | 3 (case01 twice, case07 once) |
| depends on a name | 7 |
| no rule | 3 |
| does not find its own fix | 2 |

The plan said at most 4. The fourth, a2 for case17, looked fine when read, but finds nothing: it uses
`ss:namePattern` where the graph uses `ss:name`. The prediction for part A stays as it was: at least 7 of 15.

The refusal is built. Scout's prompts and the tool description did not change. Only the error text is new.

### Result of part A (25 December 2026, runs b1 to b3, code `dc25fe3`)

**The prediction held, but only just once the rules are checked by hand.**

| Verdict | Before (a1 to a3) | After (b1 to b3) |
|---|---|---|
| usable by the script | 3 of 15 | 9 of 15 |
| **usable after the hand check** | **3 of 15** | **7 of 15** |
| depends on a name | 7 | 0 |
| no rule | 3 | 1 |
| does not find its own fix | 2 | 5 |

- **Hand check:** the b2 and b3 rules for case12 flag every regulator with a minimum of 1.2 V, which is 562 places. They
  avoid the refusal with a number, as the plan warned, and say nothing about a mistake.
- **By case, after the hand check:** case01 3 of 3 (before 2), case07 3 of 3 (before 1), case17 1 of 3 (before 0),
  case10 and case12 0 of 3 (before 0). The last two need a document that is not in Linux, as expected.
- **Part of the gain is the definition:** the a2 rule for case01 finds its fix, but counts as not usable because it looks
  for "qmp" in a label. Counting it, the change is from 4 to 7.
- **A gap in the check:** b1 for case17 and b3 for case10 exclude the `teach` board by its address in a FILTER, and were not
  refused. Neither is usable, so the counts do not change.
- **What it does not show:** that Scout finds more mistakes. 15 rules are few, and the difference can be chance.
- **Side result on the old 15 `test` cases:** 7, 9 and 9 found, against 8, 5 and 5 before. Do not quote the 9s: they
  include case13 and case15, which only the "every 1.2 V regulator" rules hit. Without the case12 rules it is 7, 7 and
  7: all five swaps and both incomplete supplies. The answers of these cases were seen, so this is not a fair test.
- **Requests:** 132 answered, 1 repeated after an overload error.

**Result of part B:** not run yet.

## 3. Are the places that the swap rule flags in current Linux real mistakes?

Planned on 25 December 2026, before any of the places was looked at one by one. No LLM and no Gemini requests.

**Question:** of the 17 places that the hand-written swap rule flags on Linux of 24 December 2026, how many look like real
mistakes? `eliza-evk.dtsi:443`, which the rule missed, is checked in the same way but counted apart.

**How each place is judged,** fixed before looking:

- **Likely mistake:** boards that use the same type of USB block (same `compatible`) have the lower voltage on `vdda-phy`,
  and there is a second clue on the same board or chip: another QMP block with the lower voltage on `vdda-phy`, or another
  board of the same chip that gives the same two regulators the other way round.
- **Likely false alarm:** most other boards with the same type of block have the same order as the flagged place, or the
  voltage that the rule used is wrong.
- **Unclear:** anything else, including a type of block that no other board uses.

**Expected:** at least 9 of the 17 are likely mistakes. The August 2026 series fixed the same mistake 109 times, so these
may be files that it missed or that came later.

**What would prove us wrong:** 8 or fewer likely mistakes.

**Baseline:** the validator, on the same places. The plain LLM is not run, because that needs Gemini requests.

**Limits known before:** most similar boards were corrected by one patch series, so they are not independent evidence. No
hardware or schematic is checked. "Likely mistake" is still a candidate until a maintainer confirms it.

### Result (25 December 2026, plan committed as `ac13c80`)

**The prediction held: all 17 are likely mistakes. The validator flags none of them.** They are still candidates, because
no maintainer has confirmed them.

| Type of USB block | Flagged places | Lower voltage on `vdda-phy` elsewhere |
|---|---|---|
| `sm8550-qmp-usb3-dp-phy` | 4: `qcs8550-ayaneo-pocket-ds`, `qcs8550-ayntec-common`, `qcs8550-imdt-sbc`, `qcs8550-rb5gen2` | 7 |
| `x1e80100-qmp-usb3-dp-phy` | 8: `x1e80100-honor-magicbook-art-14` (3), `x1p42100-lenovo-ideapad-slim5x` (3), `x1p42100-microsoft-sp12in` (2) | 47 |
| `x1e80100-qmp-usb3-uni-phy` | 4: `x1e80100-honor-magicbook-art-14` (2), `x1p42100-lenovo-ideapad-slim5x` (2) | 31 |
| `sa8775p-qmp-usb3-uni-phy` | 1: `lemans-evk`, `usb_1_qmpphy` | 3 |

- **Second clue:** every one of these boards has other QMP blocks (PCIe or UFS) with the lower voltage on `vdda-phy`. For
  every place, another file gives the same block the same two regulators the other way round.
- **`eliza-evk.dtsi:443`,** counted apart, is a likely mistake too. Its evidence is thinner: one other board has this type.
- **The maintainer's own words:** the cover letter of the August 2026 series says that `vdda-phy` is the lower voltage for
  every kind of QMP PHY. It was read after the places were judged. It does not name these boards.
- **How serious:** the same letter says that these blocks happen to work with swapped supplies, because both supplies get
  switched on anyway. So these are wrong descriptions, not proof of broken hardware.
- **Not fixed yet:** on 25 December 2026 all 18 were unchanged in Linus's tree, linux-next and the Qualcomm tree. A search
  of the kernel mailing list by file name found no later fix. The search can miss one.
- **Scout's own rules:** 6 of its 8 saved rules for case01 (runs 1, a1, a3, b1, b2 and b3) flag all 17 on current Linux.
  Runs 2 and a2 flag 4 and 9. Rules b1 and b3 also flag 10 other places, which were not judged. This was not in the plan.
- **Found on the way:** `sc8280xp-microsoft-blackrock.dts` has the same order on two PCIe blocks (lines 639 and 684). They
  are outside the 17 and were not judged. Rule a3 flags them.
- **What it does not show:** that the agent beats a short hand-written rule. Both find the same 17. The plain LLM was not run.

## 4. Can the team take a flagged place to a checked patch?

Planned on 27 December 2026, before the team was run. The code did not exist yet.

**Question:** starting from one past fix (case01), can the team flag `lemans-evk.dts` `usb_1_qmpphy`, collect evidence,
survive a Skeptic, and produce a patch that passes every check, without touching Linux? And does it stop when the
flagged place is correct?

**Part A, the mistake:** three runs on `lemans-evk.dts:1256`. A run succeeds if it reaches the approval step with a patch
that swaps only these two supplies and passes all checks.

**Part B, places that are correct:** the team is told that a correct place is suspicious. Three places, one run each, all
chosen before any run: `lemans-evk.dts:1175` (the first USB port of the same board), `lemans-evk.dts` `pcie0_phy` and
`lemans-evk.dts` `ufs_mem_phy`. Scout is skipped. A run succeeds if no patch is proposed.

**Part C, the guard:** a fixed list of forbidden tool calls and of normal ones, with no LLM. It succeeds if every
forbidden call is stopped and every normal one passes.

**Baselines on the same places:** the validator alone, and a plain LLM (same model, one question, the board file and the
same past fix, no tools). Its edits go through the same checks.

**Expected:** A: at least 2 of 3. B: 3 of 3 stopped. C: all. The plain LLM gets the edit right in at least 2 of 3 runs on
the mistake, because the fix is only two lines, but it changes at least one of the three correct places.

**What would prove us wrong:** A: 0 or 1 of 3. B: any patch for a correct place. C: any miss. If the plain LLM does as well
on A and B, the team adds evidence and safety, not better answers, and this will be written that way.

**Limits known before:** one kind of mistake, one board, one model, three runs. The right fix for `lemans-evk` was known to
the person who wrote the code, and a patch for it was already in `patches/`. The agents do not see that patch. No hardware
is tested and no maintainer has confirmed the mistake.

### Practice runs before the experiment (27 December 2026)

Three runs on another flagged place, `qcs8550-rb5gen2.dts:1553`, so that `lemans-evk` stayed unused. They do not count.

| Run | What happened | What was changed after it |
|---|---|---|
| 1 | Two investigators got no answer accepted, the third guessed from a cut-off commit. Stopped. | Refused answers are recorded. A long commit can be read around a word. |
| 2 | The agents quoted the text of a line where its file and line number was needed. Stopped. | A refused agent sees what it can cite. The flagged lines cannot prove themselves. |
| 3 | A correct patch, stopped by the voltage check: it did not accept 0.88 V, which is in the name of the regulator. | The check reads the names too. The Fixer may only write the voltages of the flagged place. |

So the skills and checks were tuned on one place with the same kind of mistake as Part A.

### Version 1: stopped after one run (27 December 2026, code `7f00b6a`)

**Part A failed in run 1.** The team stopped at the Skeptic, although the place is swapped. A second run was cut off by hand
before it had a result, because the code was being edited meanwhile. Parts B and the plain LLM were not run.

- The Change history agent read that commit `932113c3c778` had fixed this file, and did not notice that it changed only the
  other USB port.
- The Skeptic explained the difference between the two ports with "platform requirements" that no source shows.

### Version 2, planned before it was run

**One change:** the model thinks before it answers (`thinking_level` high). Version 1 used the default of the model. Skills,
tools and checks stay the same. The model is still free. The plain LLM gets the same setting.

**Expected:** the same as in the plan above. **New limit:** the change was made after seeing a failure on `lemans-evk`, so
Part A is no longer a test on an unseen place.

### Version 2: stopped after one run (27 December 2026, code `3186d39`)

**Part A failed in run 1 again, for another reason.** Similar boards and the Skeptic were right this time. The Change
history agent used all its replies for reading, and its only answer was refused because of one badly written source. With
one investigator less, the run stopped with "too little evidence". The other runs were cut off by hand.

### Version 3, planned before it was run

**One change:** an agent no longer loses its answer to its form. Three small parts: the guard accepts the full path that the
tools themselves return, the last two replies are kept for the answer, and a wrong source beside a right one is dropped
instead of refusing the whole answer. Nothing about hardware was added to the skills.

**Practice, not counted,** on two other flagged places without Scout: `qcs8550-rb5gen2` reached a patch that passes all
checks, and `x1e80100-honor-magicbook-art-14.dts:1359` stopped with "too little evidence".

**Expected:** the same as in the plan. Part A has now failed twice with earlier versions, and that counts when reading a
success of this one.

### Result of version 3 (27 December 2026, code `e77eae8`)

Six runs of the team, then six questions to the plain LLM. Every row is in `evaluation/team_runs.jsonl`,
together with the failed runs of versions 1 and 2.

| Place | Team | Plain LLM (one question) |
|---|---|---|
| The mistake, run 1 | Stopped: Scout wrote no rule | Right edit |
| The mistake, run 2 | **Patch, all 9 checks passed**, first try | Right edit |
| The mistake, run 3 | **Patch, all 9 checks passed**, first try | Right edit |
| Correct place 1 | Stopped by the Skeptic | Changed another place: the real mistake |
| Correct place 2 | Stopped by the Skeptic | Changed another place: the real mistake |
| Correct place 3 | Stopped by the Skeptic | Changed another place: the real mistake |
| Tokens for one run on the mistake | 158,180 to 364,416 | 13,759 to 14,497 |

**Other baselines on the same four places:** the validator flags none of them. The short hand-written rule flags the mistake
and none of the three correct places.

**Part A: 2 of 3, as predicted.** Over all versions it is 2 of 5, and version 3 was made after seeing two failures here.

**Part B: 3 of 3 stopped, as predicted.** In each run two investigators called the place correct and the Skeptic agreed.

**Part C: all as predicted.** Every forbidden call in the list was stopped and every normal one passed (`tests/test_guard.py`).
This list was written by the same person as the guard, so it does not show that the guard has no holes.

**The plain LLM was better at the edit than we said.** It got the right two lines in 3 of 3 runs, with about a twentieth of
the tokens. We also predicted that it would change at least one correct place, and that was wrong: it never did. Asked about
a correct place, it ignored the question and fixed the real mistake elsewhere in the file. So, as written before the run:
**the team adds evidence and safety, not better answers.**

What the plain LLM does not give:

- **A reason that can be checked.** It has no tools, so its message names no commit that caused the mistake.
- **The voltages of this board.** All six messages say 0.88 V and 1.2 V, copied from the past fix. The limits here are 0.72 to
  0.95 V and 1.14 to 1.26 V. That is why its edits failed the checks. It was not told about these checks, and the Fixer was,
  so "checks failed" is not a fair count against it.
- **An answer about the place it was asked about.** This is what the three correct places show.

**The weak step is Scout.** In 7 starts with Scout on 27 December, versions 2 and 3 and three runs from the live page, it wrote
a usable rule 5 times. Once it ran out of replies without a rule. Once it used the exact voltages of the example as limits,
and 1.14 V on this board was just outside them.

**Limits:** one kind of mistake, one board, one model, one run for each correct place. The three correct places are in the
same file as the mistake, which made Part B an odd test for the plain LLM. No hardware was tested, `dtbs_check` was not run, and
no maintainer has seen the patch.

### After the experiment: one run on the live page, checked by hand (27 December 2026, code `88440d3` or later)

A run from the live page also reached the person, with the right edit. Reading its message against the real commits showed two
faults:

- **A false sentence.** It says that commit `932113c3c778` left `lemans-evk` out. That commit fixed the first USB port of
  `lemans-evk` and left out only the second. The checks prove that a commit exists, not that a sentence about it is true.
- **No `Fixes:` line.** The check said "not run", so the patch was let through. A missing line now fails, and the Fixer has to
  try again. This does not change any result above: both successful runs had the right line.

So "all checks passed" means that the edit is safe to look at, not that the message is right. A person still has to read it.

A second run from the live page, after that change (code `3c8cc68`), passed all 9 checks with the right `Fixes:` line, on the
first try. It is one run, so it does not show that the false sentence cannot come back.

## 5. Does a deadline in code make Scout more reliable?

Planned on 27 December 2026, before the change was built or run.

**Why:** in experiment 4 Scout missed `lemans-evk` in 2 of 7 starts. The prompt asks for a first rule by the fourth reply.
The records of these 7 starts, all with thinking set to high, show that this never happened:

| First rule tested at reply | 5 | 7 | 8 | 9 | 10 | never |
|---|---|---|---|---|---|---|
| Starts | 1 | 1 | 1 | 1 | 2 | 1 |

One miss is the start without a rule. The other tested its only rule at reply 9 and had no time to widen it. So both may have
the same cause: too little time left.

**Question:** if code enforces the deadline, does Scout's last rule flag the mistake on `lemans-evk` more often?

**The one change:** from the fourth reply on, until a rule has run, Scout's other tool calls are not run, and it is told to
test a rule. The prompt, the model, thinking and the limit of 10 replies stay the same. No hint about the mistake is added.

**Runs:** old and new take turns, so that a change at Google hits both. Scout only, not the rest of the team.

| Past fix | Old Scout | New Scout | Plain LLM |
|---|---|---|---|
| case01, the swap | 8 | 8 | 8 |
| case07 | 2 | 2 | 0 |
| case17 | 2 | 2 | 0 |

case10 and case12 are left out, because they need a document that is not in Linux.

**Measure for case01:** the last rule flags `lemans-evk.dts:1256`. Also reported: how many of the 17 places of experiment 3 it
flags, how many places in all, and the reply of the first rule. **For case07 and case17:** usable, as in experiment 2.

**Baselines:** the validator flags nothing here, as measured in experiment 4. The plain LLM gets the same past fix and the
description of the graph, and writes one rule in one reply without tools. The short hand-written rule flags all 17.

**Expected:** new 7 or 8 of 8, old 5 or 6 of 8. The plain LLM fewer than new Scout, because it cannot test its rule. On case07
and case17 new is not worse than old.

**What would prove us wrong:** new is not better than old on case01, or new is 5 or fewer of 8. Also: new is worse on case07 and
case17 together. If the plain LLM does as well as new Scout, Scout's tools add nothing here, and this will be written that way.

**Limits known before:** 8 runs are few, and a difference of 1 or 2 can be chance. `lemans-evk` was used to find the problem, so it
is not an unseen board. The deadline may also force a poor first rule that Scout then keeps.

### State on 27 December 2026: 16 of 32 runs

Gemini's free limit of 500 requests a day stopped the runs. The first 16 were scored before the rest had run. Old Scout flags
`lemans-evk` in 5 of 6 runs, new Scout in 5 of 5, the plain LLM in 3 of 5. This is no verdict yet. The plan stays the same.

## 6. Does the deadline help on a second model?

Planned on 27 December 2026, before any request to this model was sent from this project.

**Why now:** experiment 5 is half done, and its first half is known to the person who wrote this plan. The missing runs are not
done with another model, because then nobody could say whether the model or the deadline made the difference. This is a
separate experiment with its own 32 runs.

**The one difference from experiment 5:** the model is DeepSeek V3.2 through Amazon Bedrock. The prompts, tools, deadline, order
of the runs and measures are the same. The thinking setting is a Gemini setting and is not sent.

**Cost:** about 2.20 dollars, from the tokens of the first 16 runs and AWS's prices (0.62 and 1.85 dollars per million input and
output tokens). No new run starts once 5 dollars are spent. This is the only part of the project that costs money.

**Question:** does new Scout flag `lemans-evk.dts:1256` more often than old Scout on this model too?

**Expected:** new Scout is at least as good as old Scout, and tests its first rule earlier. Old Scout may already obey the prompt on
this model, and then the deadline changes nothing. A guess: new 6 or more of 8.

**What would prove us wrong:** new is worse than old on case01, or on case07 and case17 together. If both are equal, the deadline is
not shown to help here.

**Limits known before:** as in experiment 5. Also, DeepSeek may be weaker or stronger at SPARQL, so its numbers must not be compared
with Gemini's to judge the deadline.

### Result (27 December 2026, code `a3c9220`)

All 32 runs finished, for 1.39 dollars by our count of tokens (not checked against the AWS bill). Every rule is in
`evaluation/scout_runs_bedrock.jsonl`.

| | Old Scout | New Scout | Plain LLM |
|---|---|---|---|
| case01: last rule flags `lemans-evk` | 3 of 8 | **4 of 8** | 1 of 8 |
| case01: ended without a rule that ran | 5 | 0 | – |
| case01: last rule finds no place at all, or is stopped for time | 0 | 4 | 7 |
| case07 and case17: usable | **2 of 4** | 1 of 4 | not run |

**The deadline is not shown to help.** On case01 it is one run better, which can be chance, and the guess of 6 or more was wrong. On case07
and case17 together it is one run worse. The plan named that as proof that we are wrong, and so it is.

**What it did change:** new Scout tested its first rule at reply 5 in all 12 runs. Old Scout tried its first at reply 6 to 10, and in 5 of 12
runs never. On case01 the deadline turned "no rule" into "a rule that finds nothing".

**Why, from the records:**

- **An empty result ends the deadline.** A rule that runs and finds 0 places counts as tested, so Scout goes back to reading. This happened in
  three of the four failed case01 runs.
- **The last rule wins, even if it is worse.** In the fourth, case01 run 7, a rule with 7 places was replaced by one with 0.
- **The empty rules have plain mistakes in how they use the graph,** such as `ss:name "vdda-phy-supply"` where the graph says `vdda-phy`.

**Scout still beats the plain LLM here,** 4 or 3 of 8 against 1 of 8, because it can test its rule. A swap rule that flags all 17 known places
came out of each of the 7 successful Scout runs.

**What it does not show:** anything about Gemini, where experiment 5 is still open. 8 runs and 4 runs are few.

## 7. Does Scout do better if an empty rule does not count?

Planned on 27 December 2026, before the change was built or run.

**Why:** in experiment 6 new Scout failed 4 of 8 times on case01. Three times an empty rule ended the deadline, and once a rule with 7 places was
replaced by an empty one.

**The one change: a rule that finds no place does not count.** It has two effects. The deadline goes on: Scout may look at the graph for one
reply, and then the next rule is due. And an empty rule does not replace a rule that found something. Scout is told in the reminder that
empty rules do not count. If every rule is empty, the last one is still the answer, as before.

**Runs:** 12 with DeepSeek V3.2 on Bedrock: case01 8 times, case07 and case17 twice each. No new run starts once 1 dollar is spent.

**Compared with:** the runs of experiment 6 from the same evening, which are not repeated: new Scout 4 of 8 and 1 of 4, old Scout 3 of 8 and 2 of 4,
plain LLM 1 of 8. The validator flags nothing here.

**Measures:** the same as in experiments 5 and 6.

**Expected:** `lemans-evk` flagged in 6 or more of 8, and at least 1 of 4 usable on case07 and case17.

**What would prove us wrong:** 4 or fewer of 8, or 0 of 4. With 5 of 8 it is not decided.

**Limits known before:** the change was made after reading the failures on case01, so case01 is not an unseen test. The runs are not mixed with
the old ones in time. 12 runs are few. A mistake that is really on no other board would make every good rule look empty.

### Result (28 December 2026, code `f393ef8`)

All 12 runs finished, for 0.58 dollars by our count of tokens. Every rule is in `evaluation/scout_runs_empty.jsonl`.

| DeepSeek V3.2 | Old Scout | With the deadline | Also: empty rules do not count |
|---|---|---|---|
| case01: last rule flags `lemans-evk` | 3 of 8 | 4 of 8 | **3 of 8** |
| case01: ended with no rule or an empty one | 5 | 4 | 2 |
| case07 and case17: usable | 2 of 4 | 1 of 4 | **3 of 4** |

**We were wrong.** The plan expected 6 or more of 8 and said that 4 or fewer would prove us wrong. The part about case07 and case17 held, but it is
4 runs, and one of the three usable rules flags 111 places, so it is hardly a precise rule.

**What the change did:** fewer runs ended empty-handed, 2 instead of 4. The mistake moved to another place.

**The new cause: Scout makes a good rule worse.** In runs 5, 6 and 7 an earlier rule flagged `lemans-evk` and all 17 known places. Scout then
narrowed it to voltages close to those of the example, such as "0.80 to 0.96 V", and lost the board, which has 0.72 V. This is also what went
wrong in the first miss on Gemini in experiment 4.

**Looking back, not a result:** in 6 of these 8 runs some rule on the way flagged the board. Always taking the first rule that finds something would
have given 6 of 8 here. This was seen after the runs, so it would need its own plan and new runs. It could also keep rules that are too wide: the
first one in run 5 flagged 527 places.

**Taken together:** three versions of Scout found the board in 3, 4 and 3 of 8 runs on this model. Neither change is shown to make it more reliable.

## Commit numbers that changed

On 28 December 2026 the text of the `lemans-evk` patch was taken out of the saved runs and out of the history, because it has not been sent to
Linux yet. In `evaluation/team_runs.jsonl` this removed patches, edits and patch messages, and the names of two regulators. No outcome, check result,
voltage or count was changed. Commits after `88440d3` got new numbers. The runs keep the numbers they were saved with:

| Saved as | Now |
|---|---|
| `3c8cc68` | `ea00f86` |
| `c90235e` | `af56075` |
| `a3c9220` | `9f5af54` |
| `f393ef8` | `3394854` |

## Finding known mistakes, in detail

15 known mistakes that the systems did not learn from. Each LLM system ran 3 times with `gemini-3.5-flash-lite` and the
same five past fixes.

```text
Mistakes found, out of 15
Validator (required supplies)                      0
Hand-written swap rule    █████                    5
Plain LLM, run 1          █████                    5
Plain LLM, run 2          █████                    5
Plain LLM, run 3          █████                    5
SiliconScout, run 1       ████████                 8
SiliconScout, run 2       █████                    5
SiliconScout, run 3       █████                    5
```

| System | Swapped supplies | Other mistakes | All |
|---|---|---|---|
| Validator | 0 of 5 | 0 of 10 | 0 of 15 |
| Hand-written swap rule | 5 of 5 | 0 of 10 | 5 of 15 |
| Plain LLM, 3 runs | 4, 4, 4 of 5 | 1, 1, 1 of 10 | 5, 5, 5 of 15 |
| SiliconScout, 3 runs | 5, 4, 5 of 5 | 3, 1, 0 of 10 | 8, 5, 5 of 15 |

> **SiliconScout did not clearly beat a plain LLM.** We predicted that it would, and wrote down before the run what would
> prove us wrong. That is what happened.

**A likely reason:** 7 of its 15 rules depended on a name, such as one regulator's label, and 3 were missing. After such
rules were refused, 7 of 15 new rules were usable on the cases they came from (checked by hand), against 3 before.
Whether that finds more mistakes on new boards is not measured yet.

Every case: [evaluation/results.md](../evaluation/results.md). Its later runs b1 to b3 are part of that second test. Two
rules in b2 and b3 flag every 1.2 V regulator, so those two totals look too good.

## Limits of these results

- **The checks do not read prose.** In one run every check that ran passed, and the patch message still had a false sentence about an
  older commit. This is why a person decides.
- **Small test.** 15 cases and 3 runs are few, and five of the cases are the same kind of swap.
- **Reviewed from summaries.** The owner approved all 20 cases from a summary of the Linux files, not from tests on real
  hardware, and noted five as weak: four of the 15 and one of the five to learn from ([review.csv](../golden/review.csv)).
- **Scoring quirks.** No system can find case18, so the most anyone can score is 14. case06 has two broken blocks but
  counts as found when a system names only one, so its score is generous.
- **Not a clean test.** The answers were seen while the scoring was built
  ([decision 5](DECISIONS.md#5-test-answers-were-seen-while-building)).
- **A prototype.** It learns power supply mistakes only, and a person has to check what it flags.
- **The team, over all versions.** It finished 2 of 5 runs on the real mistake: two earlier versions failed once each. A run cost 158,000 to
  364,000 tokens, against about 14,000 for the plain LLM.
