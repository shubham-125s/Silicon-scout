# SiliconScout

An agent that looks for hardware description mistakes in Linux device tree files for Qualcomm chips. It learns a rule from
a fix that a maintainer already made, and searches other boards for the same mistake.

**Example:** a USB block needs about 0.88 V on one power input and 1.2 V on the other. On many boards the two were
swapped. From one such fix, SiliconScout writes a rule that finds the same swap on other boards.

**Built with:** Python, LangGraph (agents), MCP (tools), RDF/OWL and SPARQL (hardware facts), Gemini, pytest, GitHub Actions.

## Results

15 known mistakes that the systems did not learn from. Each LLM system ran 3 times with `gemini-3.5-flash-lite` and the
same five past fixes:

| System | Swapped supplies | Other mistakes | All |
|---|---|---|---|
| Validator (required supplies only) | 0 of 5 | 0 of 10 | 0 of 15 |
| Hand-written swap rule | 5 of 5 | 0 of 10 | 5 of 15 |
| Plain LLM, 3 runs | 4, 4, 4 of 5 | 1, 1, 1 of 10 | 5, 5, 5 of 15 |
| SiliconScout, 3 runs | 5, 4, 5 of 5 | 3, 1, 0 of 10 | 8, 5, 5 of 15 |

- **SiliconScout did not clearly beat a plain LLM.** We predicted that it would, and wrote down before the run what would
  prove us wrong. That is what happened.
- **A likely reason:** 7 of its 15 rules depended on a name, such as one regulator's label, and 3 were missing. After such
  rules were refused, 7 of 15 new rules were usable on the cases they came from (checked by hand), against 3 before.
  Whether that finds more mistakes on new boards is not measured yet.
- **It can find real candidates:** on Linux of 24 December 2026 the swap rule flags 17 places in 8 files. All 17 pass
  a check that was fixed in advance (experiment 3), and 6 of Scout's 8 own swap rules flag them too. No maintainer has
  confirmed them yet.

**Limits:** 15 cases and 3 runs are few, and five of the cases are the same kind of swap. The owner approved all 20
cases from a summary of the Linux files, not from tests on real hardware, and noted five as weak: four of the 15 and
one of the five to learn from (`golden/review.csv`). No system can find case18, so the most anyone can score is 14. case06 has two broken blocks
but counts as found when a system names only one, so its score is generous. The answers were also seen while the scoring was built (`docs/DECISIONS.md`, decision 5).

All plans, predictions and failed runs are in [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md). Each case is in
[evaluation/results.md](evaluation/results.md). There, two rules in runs b2 and b3 flag every 1.2 V regulator, so those
two totals look too good.

## How it works

```
Linux files -> ontology -> MCP server -> Scout writes a rule -> findings -> Investigator checks each one
```

| File in `siliconscout/` | What it does |
|---|---|
| `dts.py` | Reads a whole board (includes, overrides, deletes) and keeps the file and line of every value. |
| `bindings.py` | Reads the hardware rule files and works out which supplies a block needs on each chip. |
| `ontology.py`, `schema.ttl` | Put both into one OWL/RDF graph. |
| `server.py` | MCP server that gives an agent three tools. |
| `agents.py` | The Scout and Investigator agents, built with LangGraph. |
| `evaluate.py` | Scores every system on the 15 `test` cases. |
| `swap_rule.py` | The first rule, written by hand from case01, as a baseline. |

`golden/cases.jsonl` holds 20 power supply mistakes, each from a real Linux commit, with the file before and after the fix.
Five are `teach` cases to learn from, 15 are `test` cases for scoring only.

## Run it

Needs Python 3.11 or newer. Everything except the last block works without an API key.

```sh
pip install -e . pytest ruff
pytest -q
```

Get the Linux files (Qualcomm boards and hardware rules only), at the version that the results use:

```sh
git init ../linux
git -C ../linux remote add origin https://github.com/torvalds/linux.git
git -C ../linux sparse-checkout set arch/arm64/boot/dts/qcom Documentation/devicetree/bindings
git -C ../linux fetch --depth 1 --filter=blob:none origin a79543c10b2022bbe6bc557a4c2f945f3b959e9e
git -C ../linux checkout FETCH_HEAD
```

Reproduce the results. Each command takes a few minutes, and Linux is only read:

```sh
python -m siliconscout.swap_rule ../linux/arch/arm64/boot/dts/qcom
python -m siliconscout.ontology ../linux build/ontology.ttl
python -m siliconscout.evaluate score ../linux   # writes evaluation/results.md
python -m siliconscout.evaluate rules ../linux   # which learned rules are usable
```

Run the agents. Put `GEMINI_API_KEY=...` and `GEMINI_MODEL=gemini-3.5-flash-lite` in a file named `.env`:

```sh
python -m siliconscout.agents case01 --limit 3   # starts the MCP server itself, needs build/ontology.ttl
python -m siliconscout.evaluate learn 1          # Scout on each teach case
python -m siliconscout.evaluate plain 1          # the plain LLM on each test case
```

Gemini's free tier has a daily limit, and Google may use what is sent to it to improve its products. The agents only send
public Linux data. Without `GEMINI_MODEL` they use `gemini-3.8-flash`, which allowed 20 requests a day when we ran it.

## Ontology

```
Board -usesChip-> Chip
Block -onBoard-> Board      Block -ofType-> BlockType -hasRule-> SupplyRule
Block -hasSupply-> Supply -fedBy-> Regulator -minimum/maximum-> Voltage
```

Built from Linux of 24 December 2026:

| | Boards | Blocks | Supplies | Regulators | Facts |
|---|---|---|---|---|---|
| Default (golden `test` boards left out) | 373 | 15,518 | 18,463 | 12,254 | 399,689 |
| `--all-boards` | 393 | 16,546 | 19,798 | 13,024 | 424,868 |

- Every supply and voltage in the default graph was checked against the line it cites: 40,597 checked, 0 wrong.
- The swap rule, written as a query on all boards, finds the same 17 nodes as `swap_rule.py` and one more:
  `eliza-evk.dtsi:443`. The rule missed it because the voltages are in a file that only the `.dts` includes.
  It is a candidate, not a confirmed bug.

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
| `run_rule` | Runs a rule, which is a SPARQL SELECT that returns `?source`. Reports each suspicious place once. Refuses rules that depend on a name. |

- The agent writes the queries, so `FROM` (can open local files) and `SERVICE` (calls other computers) are refused.
- `rdflib` tries every pair when a query names two supplies. The server matches connected patterns first instead, which
  took one query from over 30 seconds to 0.23 seconds.
- A query is stopped after 30 seconds. A graph that contains `test` boards is refused.
- The first query loads the graph, which took 18 seconds. The swap rule then took 0.2 seconds and found 17 places.
- There is no search over the binding texts yet. Supply names, required flags and descriptions are in the graph.

## Agents

- **Scout** gets one `teach` case, writes a rule as a SPARQL query, tests it with `run_rule` and improves it.
- **Investigator** gets one finding, looks for evidence with `query_ontology`, and answers `likely_mistake`,
  `not_a_mistake` or `unsure`. It has finished only two real runs, and one of its two verdicts had evidence.

Safeguards in code, not in the prompt:

- The rule and findings are taken from the tool results, not from what the model says it found.
- A verdict that cites nothing beyond the finding itself, or a place that no tool returned, becomes `unsure`.
- Each agent run stops after 10 model calls, and the agent is told how many it has left. Only the first findings are
  investigated (3 by default).
- Progress is saved after each step in `build/runs.sqlite`. If a run stops, the same command continues it.
- Scout sees only the chosen case. It has no `past_fixes` tool, so it cannot look at the others.

## How the scoring works

Each `test` board is rebuilt with its file from before the fix, on Linux of 24 December 2026. A system scores if it
flags the part of the board that the maintainer fixed. A rule must also stop flagging that part after the fix.
CI scores the saved answers again on every push and fails if the numbers cannot be reproduced. It needs no key.

- The validator is this project's own check for missing required supplies, not the kernel's `dtbs_check`. It does find
  `teach` case17, which came from a real `dtbs_check` error. No `test` case breaks a "required" rule.
- Cases 15 and 19 need a document that is not in Linux. In case18 a second file now has the same fix, so the mistake
  cannot be rebuilt. These three count as data failures.
- The hand-written rule also flagged 11 parts that the scored fix did not change. 10 of them are no longer swapped in
  Linux of 24 December 2026. The other one is `eliza-evk.dtsi:443`, listed above as a candidate.

## The hand-written swap rule

The rule: a USB QMP PHY needs a lower voltage on `vdda-phy` than on `vdda-pll`.

It was run on all Qualcomm board files as they were just before maintainers fixed this mistake in August 2026.

- It flagged all 109 swapped USB PHY nodes that the maintainers' series corrected (in the 63 fixed files present at that point).
- It flagged no USB node that the series left unchanged.
- On Linux of 24 December 2026 it still flags 17 nodes in 8 files. Similar boards support all 17, but they are candidates
  until a maintainer confirms them. See experiment 3 in [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

It was written by hand after reading the fix, and scored on the same patch series, so this only shows that repeats exist.

`scripts/build_golden.py` rebuilds the golden cases. It needs commit history, so clone Linux with
`--shallow-since=2024-06-01` for that.

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the Linux files: files in `golden/files` come from the Linux kernel and keep the licence stated at the top of each file.
