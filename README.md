# SiliconScout

Finds hardware description mistakes in Linux device tree files for Qualcomm chips, and learns a rule from each fix.

**Status: day 1 of 3.** The golden set, one hand-written rule, the ontology, the MCP server, the two agents and the
evaluation exist. In three runs, SiliconScout found 8, 5 and 5 of 15 known mistakes, and a plain LLM found 5 each time.
So it did not clearly beat the plain LLM. See "Evaluation".

## What exists

- `golden/cases.jsonl`: 20 power supply mistakes, each from a real Linux commit, with the file before and after the fix.
- `golden/review.csv`: the same cases as a checklist for human review. No case has been checked by a person yet.
- `siliconscout/swap_rule.py`: the first rule, written from case01.
- `siliconscout/dts.py`: reads a whole board (includes, overrides, deletes) and keeps the file and line of every value.
- `siliconscout/bindings.py`: reads the hardware rule files and works out which supplies a block needs on each chip.
- `siliconscout/ontology.py` and `schema.ttl`: put both into one OWL/RDF graph.
- `siliconscout/server.py`: MCP server that gives an agent three tools.
- `siliconscout/evaluate.py`: scores every system on the 15 `test` cases. Results: `evaluation/results.md`.
- `siliconscout/agents.py`: the Scout and Investigator agents, built with LangGraph.

## First result

The rule: a USB QMP PHY needs a lower voltage on `vdda-phy` than on `vdda-pll`.

It was run on all Qualcomm board files as they were just before maintainers fixed this mistake in August 2026.

- It flagged all 109 swapped USB PHY nodes that the maintainers' series corrected (in the 63 fixed files present at that point).
- It flagged no USB node that the series left unchanged.
- On Linux of 24 December 2026 it still flags 17 nodes in 8 files. These are candidates, not confirmed bugs.

Limits: this is one mistake type, the rule was written by hand after reading the fix, and it was scored on the same series.
It shows that repeats exist and can be found. It does not yet show that an agent can learn the rule itself.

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

- Every supply and voltage was checked against the line it cites: 43,276 checked, 0 wrong.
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
| `run_rule` | Runs a rule, which is a SPARQL SELECT that returns `?source`. Reports each suspicious place once. |

- The agent writes the queries, so `FROM` (can open local files) and `SERVICE` (calls other computers) are refused.
- `rdflib` tries every pair when a query names two supplies. The server matches connected patterns first instead, which
  took one query from over 30 seconds to 0.23 seconds.
- A query is stopped after 30 seconds. A graph that contains `test` boards is refused.
- The first query loads the graph, which took 18 seconds. The swap rule then took 0.2 seconds and found 17 places.
- There is no search over the binding texts yet. Supply names, required flags and descriptions are in the graph.

## Agents

```
load_case -> Scout -> Investigator (once per finding) -> end
```

- **Scout** gets one `teach` case, writes a rule as a SPARQL query, tests it with `run_rule` and improves it.
- **Investigator** gets one finding, looks for evidence with `query_ontology`, and answers `likely_mistake`,
  `not_a_mistake` or `unsure`.

Safeguards in code, not in the prompt:

- The rule and findings are taken from the tool results, not from what the model says it found.
- A verdict that cites nothing beyond the finding itself, or a place that no tool returned, becomes `unsure`.
- Each agent run stops after 10 model calls, and the agent is told how many it has left. Only the first findings are investigated (3 by default).
- Progress is saved after each step in `build/runs.sqlite`. If a run stops, the same command continues it.
- Scout sees only the chosen case. It has no `past_fixes` tool, so the case01 test stays fair.

### Real runs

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

Gemini's free tier has a small daily limit, and Google may use what is sent to it to improve its products. The agents
only send public Linux data. `GEMINI_MODEL` in `.env` changes the model (default `gemini-3.8-flash`).

## Evaluation

Each `test` board is rebuilt with its file from before the fix, on Linux of 24 December 2026. A system scores if it
flags the part of the board that the maintainer fixed. A rule must also stop flagging that part after the fix.

| System | Swapped supplies | Other mistakes | All |
|---|---|---|---|
| Validator (required supplies only) | 0 of 5 | 0 of 10 | 0 of 15 |
| Hand-written swap rule | 5 of 5 | 0 of 10 | 5 of 15 |
| Plain LLM, 3 runs | 4, 4, 4 of 5 | 1, 1, 1 of 10 | 5, 5, 5 of 15 |
| SiliconScout, 3 runs | 5, 4, 5 of 5 | 3, 1, 0 of 10 | 8, 5, 5 of 15 |

Both LLM systems used `gemini-3.5-flash-lite` and the same five past fixes. **SiliconScout did not clearly beat the plain
LLM.** We predicted that it would, and wrote down before the run that a tie in 2 of 3 runs would prove us wrong. That
is what happened. Details are in `docs/EXPERIMENTS.md`.

Two earlier rules, learned from case01 only, found 5 and 2 of 15.

Scout may no longer write rules that depend on a name (experiment 2, part A). On the `teach` cases, 7 of 15 rules are now
usable after a hand check, against 3 of 15 before. Whether that finds more mistakes on new boards is not measured yet.
Runs b1 to b3 in `evaluation/results.md` include two rules that flag every 1.2 V regulator, so their totals look too good.

`evaluation/results.md` has each case and the cause of each miss: agent, tool, data, or not learned yet.

- 3 runs and 15 cases are few, and five of the cases are the same kind of swap.
- The validator is this project's own check for missing required supplies, not the kernel's `dtbs_check`. It does find
  `teach` case17, which came from a real `dtbs_check` error. No `test` case breaks a "required" rule.
- Cases 15 and 19 need a document that is not in Linux. In case18 a second file now has the same fix, so the mistake
  cannot be rebuilt. These three count as data failures.
- The hand-written rule also flagged 11 parts that the scored fix did not change. 10 of them are no longer swapped in
  Linux of 24 December 2026. The other one is `eliza-evk.dtsi:443`, listed above as a candidate.
- No person has checked the golden cases yet.
- The `test` answers were seen while the scoring was built. See `docs/DECISIONS.md`, decision 5.

CI scores the saved answers again on every push and fails if the numbers cannot be reproduced. It needs no key.

## Run it

```sh
pip install rdflib pyyaml "mcp>=2" langgraph langgraph-checkpoint-sqlite langchain-google-genai pytest ruff
pytest -q
python -m siliconscout.swap_rule path/to/linux/arch/arm64/boot/dts/qcom
python -m siliconscout.ontology path/to/linux build/ontology.ttl   # about 3 minutes, Linux is only read
python -m siliconscout.server   # MCP server over stdio, needs build/ontology.ttl
python -m siliconscout.agents case01 --limit 3   # needs GEMINI_API_KEY=... in .env, starts the MCP server itself
python -m siliconscout.evaluate score ../linux   # about 3 minutes, no LLM
python -m siliconscout.evaluate rules ../linux   # no LLM: which learned rules are usable
python -m siliconscout.evaluate learn 1   # Scout on each teach case, uses Gemini
python -m siliconscout.evaluate plain 1   # the plain LLM on each test case, uses Gemini
```

## Get the Linux files (Qualcomm boards and hardware rules only)

```sh
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/torvalds/linux.git ../linux
git -C ../linux sparse-checkout set arch/arm64/boot/dts/qcom Documentation/devicetree/bindings
git -C ../linux checkout
python -m siliconscout.swap_rule ../linux/arch/arm64/boot/dts/qcom
```

`scripts/build_golden.py` needs commit history, so clone with `--shallow-since=2024-06-01` instead of `--depth 1` to rebuild the cases.

## Plan

| Day | Goal |
|---|---|
| 1 | Golden cases, first rule, human review of the cases |
| 2 | Ontology from the hardware rule files, and the MCP server |
| 3 | LangGraph Scout and Investigator agents, evaluation in CI, results |

## Data licence

Files in `golden/files` come from the Linux kernel and keep the licence stated at the top of each file.
