# SiliconScout

Finds hardware description mistakes in Linux device tree files for Qualcomm chips, and learns a rule from each fix.

**Status: day 1 of 3.** The golden set, one hand-written rule and the ontology exist. The MCP server and agents are not built yet.

## What exists

- `golden/cases.jsonl`: 20 power supply mistakes, each from a real Linux commit, with the file before and after the fix.
- `golden/review.csv`: the same cases as a checklist for human review. No case has been checked by a person yet.
- `siliconscout/swap_rule.py`: the first rule, written from case01.
- `siliconscout/dts.py`: reads a whole board (includes, overrides, deletes) and keeps the file and line of every value.
- `siliconscout/bindings.py`: reads the hardware rule files and works out which supplies a block needs on each chip.
- `siliconscout/ontology.py` and `schema.ttl`: put both into one OWL/RDF graph.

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
| Default (golden `test` boards left out) | 373 | 15,518 | 18,463 | 12,254 | 387,435 |
| `--all-boards` | 393 | 16,546 | 19,798 | 13,024 | 411,844 |

- Every supply and voltage was checked against the line it cites: 43,276 checked, 0 wrong.
- The swap rule, written as a query on all boards, finds the same 17 nodes as `swap_rule.py` and one more:
  `eliza-evk.dtsi:443`. The rule missed it because the voltages are in a file that only the `.dts` includes.
  It is a candidate, not a confirmed bug.

Limits:

- The default graph leaves out the 20 boards that use a file from a `test` case, because current Linux already has
  those fixes. Never score with `--all-boards`.
- The USB QMP PHY rule file does not state a voltage, so the 0.88 V / 1.2 V rule cannot be looked up. It has to be learned.
- The 39 overlay files (`.dtso`) are not read. Two Chrome OS keyboard files are outside the partial checkout.

## Run it

```sh
pip install rdflib pyyaml pytest ruff
pytest -q
python -m siliconscout.swap_rule path/to/linux/arch/arm64/boot/dts/qcom
python -m siliconscout.ontology path/to/linux build/ontology.ttl   # about 3 minutes, Linux is only read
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
