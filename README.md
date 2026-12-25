# SiliconScout

Finds hardware description mistakes in Linux device tree files for Qualcomm chips, and learns a rule from each fix.

**Status: day 1 of 3.** The golden set and one hand-written rule exist. The ontology, MCP server and agents are not built yet.

## What exists

- `golden/cases.jsonl`: 20 power supply mistakes, each from a real Linux commit, with the file before and after the fix.
- `golden/review.csv`: the same cases as a checklist for human review. No case has been checked by a person yet.
- `siliconscout/swap_rule.py`: the first rule, written from case01.

## First result

The rule: a USB QMP PHY needs a lower voltage on `vdda-phy` than on `vdda-pll`.

It was run on all Qualcomm board files as they were just before maintainers fixed this mistake in August 2026.

- It flagged all 109 swapped USB PHY nodes that the maintainers' series corrected (in the 63 fixed files present at that point).
- It flagged no USB node that the series left unchanged.
- On Linux of 24 December 2026 it still flags 17 nodes in 8 files. These are candidates, not confirmed bugs.

Limits: this is one mistake type, the rule was written by hand after reading the fix, and it was scored on the same series.
It shows that repeats exist and can be found. It does not yet show that an agent can learn the rule itself.

## Run it

```sh
pip install pytest ruff
pytest -q
python -m siliconscout.swap_rule path/to/linux/arch/arm64/boot/dts/qcom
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
