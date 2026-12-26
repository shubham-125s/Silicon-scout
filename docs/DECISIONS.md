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
