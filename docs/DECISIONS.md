# Design decisions

This file starts with step 4. Earlier choices are explained in [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. How to show a system the mistake (25 December 2026)

- **Options:** (a) use the Linux version from before each fix, (b) put the old file into one fixed Linux version.
- **Choice:** b.
- **Reason:** one download and one graph for all cases, so CI can repeat it. The price: case18 cannot be rebuilt, because
  a second file now has the same fix, and two files that were renamed in Linux need a small table.

## 2. What counts as found

- **Options:** (a) the exact line, (b) the part of the board that the fix changed.
- **Choice:** b, and a rule must also stop flagging that part after the fix.
- **Reason:** a missing supply has no line to point at. Without the second condition, a rule that flags everything would
  score 15 of 15.

## 3. Where the LLM runs

- **Options:** (a) call Gemini in CI, (b) save the answers in the repo and only score them in CI.
- **Choice:** b.
- **Reason:** no key in CI, no daily limit, and the same numbers every time. CI fails if they cannot be reproduced.

## 4. The validator baseline

- **Options:** (a) the kernel's `dtbs_check`, (b) our own query for required supplies that are missing.
- **Choice:** b.
- **Reason:** it uses the graph we already have. It checks much less than `dtbs_check`, so its 0 of 15 says nothing
  about `dtbs_check`.

## 5. Test answers were seen while building

While building step 4, all 20 golden cases were printed, including the answers of the `test` cases, to see how the
old files fit into today's Linux. This breaks the rule to use only `teach` cases while building. The scored rules were
written before that, and the agents never got the answers. The scoring code and the plain LLM's prompt were written
after it. From now on, changes to the prompts could be influenced by it, so they need new cases to be tested fairly.

## 6. How to recognise a rule that depends on a name (25 December 2026)

- **Options:** (a) search the rule for known regulator and board names, (b) read the parsed query, and allow fixed text
  only for supply names, chip names, `compatible` texts and what the bindings say.
- **Choice:** b.
- **Reason:** with (a), a part of a name such as `l3j` slips through. With (b), anything unknown is refused.
- **The price:** some general rules are refused too, such as a2 for case01, which looks for "qmp" in a label. Numbers are
  not checked, so a voltage that only one board has can still slip through.

## 7. How to lay out the documentation

- **Options:** (a) one long README, (b) a short README with diagrams, and the details in `docs/ARCHITECTURE.md`.
- **Choice:** b.
- **Reason:** a reader sees the problem, the results and the limits first. The diagrams are Mermaid and text, so they
  stay editable and need no image files.

## 8. How agents get permission to use a tool (27 December 2026)

- **Options:** (a) tell each agent in its prompt what it may do, (b) check every call in code, outside the agents.
- **Choice:** b. `guard.py` sees every call before the tool does and answers allow, block or ask a person.
- **Reason:** an agent can ignore its prompt, and text from a commit message could tell it to. The guard cannot be talked to.

## 9. What a person approves

- **Options:** (a) the run, (b) the exact patch text.
- **Choice:** b. The approval holds the SHA-256 of the patch, and the guard compares it when the patch is saved.
- **Reason:** with (a), a patch that changes after the click would still count as approved.

## 10. Where changes are made

- **Options:** (a) a branch in the Linux folder, (b) a copy of the board files for each run.
- **Choice:** b. The Linux folder is only read. No tool can send anything anywhere.
- **Reason:** nothing the agents do can harm the original, and deleting a run is deleting one folder.

## 11. Which steps use an LLM

- **Options:** (a) all of them, (b) only those that need judgement.
- **Choice:** b. Scout, three investigators, Skeptic and Fixer use the LLM. The Tester and the decision to go on are code.
- **Reason:** a check that an LLM could pass by arguing is not a check.

## 12. How a run is recorded

- **Options:** (a) our own log and a separate trace, (b) OpenTelemetry only, with the live page reading the same records.
- **Choice:** b. Records are saved as JSON lines per run, and also sent to an OpenTelemetry collector if one is configured.
- **Reason:** what the page shows cannot differ from what was recorded, and any OpenTelemetry viewer can read it.

## 13. The live page

- **Options:** (a) keep the "no web frontend" rule in `CLAUDE.md`, (b) one local page without a framework.
- **Choice:** b, asked for by the owner. The rule in `CLAUDE.md` is changed to match.
- **Reason:** a person has to see the evidence to approve a patch.

## 14. Change history as a source

- **Options:** (a) download two years of Linux history, (b) ask GitHub for the changes of one file and keep the answers.
- **Choice:** b.
- **Reason:** small and quick. Commits that are the answer of a `test` case are removed in code before an agent sees them.

## 15. Checking the patch

- **Options:** (a) our own checks only, (b) also the kernel's own compiler (`dtc`) and patch checker (`checkpatch.pl`).
- **Choice:** b, built from the same Linux commit. The kernel's `dtbs_check` is still missing, because one of its parts
  (`pylibfdt`) has no ready-made package for Windows.
- **Accepted on purpose:** `checkpatch.pl` reports a missing `Signed-off-by`. Only a person may sign, so agents never add it.

## 16. How long the model thinks

- **Options:** (a) the default of the model, (b) `thinking_level` high for every agent.
- **Choice:** b, after version 1 of [experiment 4](EXPERIMENTS.md#4-can-the-team-take-a-flagged-place-to-a-checked-patch) failed.
- **Reason:** two agents had misread evidence that was in front of them. One run before and one after is too little to say how
  much it helps.

## 17. When an agent's answer counts

- **Options:** (a) accept any answer, (b) refuse an answer if one source is wrong, (c) drop wrong sources and refuse the
  answer only if no source beyond the flagged lines is left.
- **Choice:** c. Two of the replies are kept for the answer and one correction.
- **Reason:** with b, a right answer was lost to one badly written source. With a, an agent could make up its evidence.

## 18. A second model that costs money

- **Options:** (a) wait for Gemini's daily limit, (b) finish experiment 5 on another model, (c) a separate experiment on another
  model.
- **Choice:** c, with DeepSeek V3.2 on Amazon Bedrock and a limit of 5 dollars, because the owner wanted a result the same day. Gemini
  stays the default everywhere else.
- **Reason:** b would mix two changes. The same model was used through Bedrock in an earlier project of the owner.

## 19. Keeping the two changes to Scout

- **Options:** (a) go back to the Scout of experiment 4, (b) keep the deadline and "empty rules do not count", (c) go on changing Scout.
- **Choice:** b for now, and stop changing it.
- **Reason:** neither change is shown to help or to harm. They remove runs that end without any rule, which are the least useful to a person. Each
  further change tried on the same few cases makes a lucky result more likely, so the next one needs past fixes that were not used yet.

## 20. A public demo that replays one recorded run

- **Options:** (a) host the live page with a model behind it, (b) a video, (c) a static page that plays back a saved run.
- **Choice:** c, on GitHub Pages, as one plain HTML file.
- **Reason:** it is free, needs no key and cannot be misused, and visitors can still open every step. The guard's answers are computed by
  the real guard, and a test fails if they are out of date. The page says that it is a recording of a run that went well, and how many did not.
  The edit and the patch message are held back until the patch has been sent.
