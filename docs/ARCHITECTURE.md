# Architecture

[Back to the README](../README.md)

[Code](#code) · [Ontology](#ontology) · [MCP tools](#mcp-tools) · [Agents](#agents) · [Patch team](#patch-team) · [Scoring](#scoring) ·
[The hand-written swap rule](#the-hand-written-swap-rule)

## Code

| File in `siliconscout/` | What it does |
|---|---|
| `dts.py` | Reads a whole board (includes, overrides, deletes) and keeps the file and line of every value. |
| `bindings.py` | Reads the hardware rule files and works out which supplies a block needs on each chip. |
| `ontology.py`, `schema.ttl` | Put both into one OWL/RDF graph. |
| `server.py` | MCP server that gives an agent four tools. |
| `agents.py` | The Scout and Investigator agents, built with LangGraph. |
| `evaluate.py` | Scores every system on the 15 `test` cases. |
| `team.py` | The patch team: from a flagged place to a checked patch, built with LangGraph. |
| `guard.py` | Decides every tool call of the team: allow, block or ask a person. |
| `workshop.py` | Second MCP server: rule files, change history, a safe copy to edit, and the checks. |
| `telemetry.py` | OpenTelemetry records of every step, saved per run. |
| `live.py`, `live.html` | The local page that shows a run and takes the decision. |
| `evaluate_team.py` | Runs experiment 4. |
| `swap_rule.py` | The first rule, written by hand from case01, as a baseline. |

## Ontology

```mermaid
flowchart LR
    Board -->|usesChip| Chip
    Block -->|onBoard| Board
    Block -->|ofType| BlockType
    BlockType -->|hasRule| SupplyRule
    Block -->|hasSupply| Supply
    Supply -->|fedBy| Regulator
    Regulator -->|"minimum, maximum"| Voltage
```

Built from Linux of 24 December 2026:

| | Boards | Blocks | Supplies | Regulators | Facts |
|---|---|---|---|---|---|
| Default (golden `test` boards left out) | 373 | 15,518 | 18,463 | 12,254 | 399,689 |
| `--all-boards` | 393 | 16,546 | 19,798 | 13,024 | 424,868 |

- Every supply and voltage in the default graph was checked against the line it cites: 40,597 checked, 0 wrong.
- The swap rule, written as a query on all boards, finds the same 17 places as `swap_rule.py` and one more:
  `eliza-evk.dtsi:443`. The script missed it because the voltages are in a file that only the `.dts` includes.

Limits:

- The default graph leaves out the 20 boards that use a file from a `test` case, because current Linux already has
  those fixes. Never score with `--all-boards`.
- The USB QMP PHY rule file does not state a voltage, so the 0.88 V / 1.2 V rule cannot be looked up. It has to be learned.
- The 39 overlay files (`.dtso`) are not read. Two Chrome OS keyboard files are outside the partial checkout.

## MCP tools

| Tool | What it does |
|---|---|
| `query_ontology` | Runs a SPARQL SELECT on the graph. At most 100 rows. Its description holds the vocabulary and an example that compares similar boards. |
| `past_fixes` | Returns the `teach` cases only. |
| `similar_wiring` | Compares one supply setting with the same supplies on the same board and on others, with a count. |
| `run_rule` | Runs a rule, which is a SPARQL SELECT that returns `?source`. Reports each suspicious place once. Refuses rules that depend on a name. |

- The agent writes the queries, so `FROM` (can open local files) and `SERVICE` (calls other computers) are refused.
- `rdflib` tries every pair when a query names two supplies. The server matches connected patterns first instead, which
  took one query from over 30 seconds to 0.23 seconds.
- A query is stopped after 30 seconds. A graph that contains `test` boards is refused.
- The first query loads the graph, which took 18 seconds. The swap rule then took 0.2 seconds and found 17 places.
- There is no search over the binding texts yet. Supply names, required flags and descriptions are in the graph.

## Agents

```mermaid
flowchart LR
    A["load one past fix"] --> B["Scout<br/>query, write a rule, run it"]
    B --> C{"findings left<br/>to check?"}
    C -->|yes| D["Investigator<br/>one finding"]
    D --> C
    C -->|no| E["end"]
```

- **Scout** gets one `teach` case, writes a rule as a SPARQL query, tests it with `run_rule` and improves it.
- **Investigator** gets one finding, looks for evidence with `query_ontology`, and answers `likely_mistake`,
  `not_a_mistake` or `unsure`. It has finished only two real runs, and one of its two verdicts had evidence. It is not
  part of the scores.

Safeguards in code, not in the prompt:

- The rule and findings are taken from the tool results, not from what the model says it found.
- A verdict that cites nothing beyond the finding itself, or a place that no tool returned, becomes `unsure`.
- Each agent run stops after 10 model calls, and the agent is told how many it has left. Only the first findings are
  investigated (3 by default).
- Progress is saved after each step in `build/runs.sqlite`. If a run stops, the same command continues it.
- Scout sees only the chosen case. It has no `past_fixes` tool, so it cannot look at the others.

## Patch team

```mermaid
flowchart LR
    S["Scout"] --> H["Hardware rules"] & B["Similar boards"] & C["Change history"]
    H & B & C --> K["Skeptic"]
    K -->|stands| F["Fixer"]
    K -->|refuted, or too little evidence| X["stop"]
    F --> T["Tester<br/>no LLM"]
    T -->|failed, at most 3 tries| F
    T -->|passed| P["a person"]
    P -->|approved| W["saved patch"]
```

- **Three investigators work at the same time,** each with its own source: the binding files, the ontology, and Linux's
  change history on GitHub. None sees what the others found.
- **The Skeptic** gets the three reports and tries to prove that the place is correct.
- **Code decides whether to go on,** not an agent: the Skeptic must fail to refute it, no investigator may call the place
  correct, and at least two must support the mistake. The bindings say nothing about these voltages, so for this kind of
  mistake the other two both have to.
- **The Fixer** edits a copy of the board files. If a check fails, it gets the result back, at most three times.
- **Instructions are skills:** `skills/<name>/SKILL.md` says what an agent should do. `guard.py` says what it may do.

### The guard

Every tool call passes `Guard.call`, also those made by code. An agent cannot be talked past it, because it reads no text
except the call itself.

| Decision | When |
|---|---|
| allow | The agent has this tool, and the file is a board file. |
| block | A tool the agent does not have, a path outside the board files, an edit of any other file than the flagged one, a call that contains a key, or more than 12 calls. |
| ask | Saving the patch. The approval holds the SHA-256 of the patch that was on the screen, so another patch does not pass. |

A test plays the worst case: a commit message contains orders, and the agent obeys. Both of its calls are blocked.
No tool can send anything, and the workshop process does not get the Gemini key.

### An answer has to be backed

A report counts only if it names places that a tool returned in that run, and at least one beyond the flagged lines.
Otherwise it goes back to the agent. This shows that the source exists, not that the agent understood it. In a practice
run an agent cited a real commit for a wrong conclusion.

### The checks

| Check | How |
|---|---|
| Nothing else changed | Both versions of the whole board are read and compared. |
| The mistake is gone | Scout's rule flags the old version and not the new one. |
| Linux's compiler accepts it | `dtc` from the same Linux commit, no new warning. |
| The patch applies to Linux | `git apply --check` on the original file. |
| Linux's patch checker accepts it | `checkpatch.pl`, apart from the signature that only a person may add. |
| Voltages in the message are real | Each number is a limit or in the name of a regulator used here. |
| Commits in the message exist | They are in the history of this file. |
| Fixes names the change that caused it | That commit added the flagged line. The code writes the `Fixes:` line, not the agent. |
| Left for a person to sign | No signature or review was made up. |

If a tool is missing, the check says "not run". `dtbs_check` is not included, and nothing is tested on hardware.

### Records

Each run writes OpenTelemetry records to `build/runs/<run>/trace.jsonl`: agents, model calls with their tokens, tool calls
with the guard's decision, refused answers and the person's decision. The names follow OpenTelemetry's conventions for
generative AI. The live page reads this file and nothing else, so it can also replay a run. Set
`OTEL_EXPORTER_OTLP_ENDPOINT` to send the records to a collector as well.

## Scoring

Each `test` board is rebuilt with its file from before the fix, on Linux of 24 December 2026. A system scores if it
flags the part of the board that the maintainer fixed. A rule must also stop flagging that part after the fix.
CI scores the saved answers again on every push and fails if the numbers cannot be reproduced. It needs no key.

- The validator is this project's own check for missing required supplies, not the kernel's `dtbs_check`. It does find
  `teach` case17, which came from a real `dtbs_check` error. No `test` case breaks a "required" rule.
- Cases 15 and 19 need a document that is not in Linux. In case18 a second file now has the same fix, so the mistake
  cannot be rebuilt. These three count as data failures.
- The hand-written rule also flagged 11 parts that the scored fix did not change. 10 of them are no longer swapped in
  Linux of 24 December 2026. The other one is `eliza-evk.dtsi:443`.

## The hand-written swap rule

The rule: a USB QMP PHY needs a lower voltage on `vdda-phy` than on `vdda-pll`.

It was run on all Qualcomm board files as they were just before maintainers fixed this mistake in August 2026.

- It flagged all 109 swapped USB PHY nodes that the maintainers' series corrected (in the 63 fixed files present at that point).
- It flagged no USB node that the series left unchanged.
- On Linux of 24 December 2026 it still flags 17 nodes in 8 files. See
  [experiment 3](EXPERIMENTS.md#3-are-the-places-that-the-swap-rule-flags-in-current-linux-real-mistakes).

It was written by hand after reading the fix, and scored on the same patch series, so this only shows that repeats exist.

`scripts/build_golden.py` rebuilds the golden cases. It needs commit history, so clone Linux with
`--shallow-since=2024-06-01` for that.
