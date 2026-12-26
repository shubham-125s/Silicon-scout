# SiliconScout

[![ci](https://github.com/shubham-125s/Silicon-scout/actions/workflows/ci.yml/badge.svg)](https://github.com/shubham-125s/Silicon-scout/actions/workflows/ci.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

**Learns a hardware description mistake from one Linux fix, then looks for the same mistake on other Qualcomm boards.**

Python · LangGraph · MCP · RDF/OWL and SPARQL · Gemini · pytest · GitHub Actions

[The problem](#the-problem) · [How it works](#how-it-works) · [Results](#results) ·
[Found in current Linux](#found-in-current-linux) · [Quick start](#quick-start) · [Limits](#limits)

## The problem

Linux describes each circuit board in a *device tree* file, which says which power supply feeds which part.
A USB block needs a **low** voltage (about 0.88 V) on one input and a **higher** one (1.2 V) on the other.
On many boards the two were swapped:

```diff
 &usb_1_qmpphy {
-	vdda-phy-supply = <&vreg_l1c>;   /* 1.14 V: too high for this input */
-	vdda-pll-supply = <&vreg_l7a>;   /* 0.72 V */
+	vdda-phy-supply = <&vreg_l7a>;   /* 0.72 V */
+	vdda-pll-supply = <&vreg_l1c>;   /* 1.14 V */
 };
```

The wrong version is still valid and compiles, so the mistake is easy to miss and to copy to the next board.

## How it works

```mermaid
flowchart LR
    L["Linux board files<br/>and bindings"] --> O["Ontology<br/>facts with file and line"]
    O --> M["MCP server<br/>3 tools"]
    F["One past fix"] --> S["Scout agent<br/>writes a rule"]
    S <--> M
    S --> R["Flagged places"]
    R --> I["Investigator agent<br/>looks for evidence"]
    I <--> M
    I --> P["A person decides"]
```

1. **Read the boards.** Every supply and voltage goes into one graph, with the file and line it came from.
2. **Learn.** Scout reads one fixed mistake and writes a rule as a SPARQL query.
3. **Search.** The rule runs on every board.
4. **Check.** The Investigator looks for evidence for or against a flagged place.

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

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

Every case: [evaluation/results.md](evaluation/results.md). Its later runs b1 to b3 are part of that second test. Two
rules in b2 and b3 flag every 1.2 V regulator, so those two totals look too good.

## Found in current Linux

On Linux of 24 December 2026 the swap rule flags **17 places in 8 files**.

| Board files | Places |
|---|---|
| `x1e80100-honor-magicbook-art-14` | 5 |
| `x1p42100-lenovo-ideapad-slim5x` | 5 |
| `x1p42100-microsoft-sp12in` | 2 |
| `qcs8550-ayaneo-pocket-ds`, `-ayntec-common`, `-imdt-sbc`, `-rb5gen2` | 1 each |
| `lemans-evk` | 1 |

- All 17 pass a check that was fixed in advance: similar boards and other blocks on the same board support each one.
- 6 of Scout's 8 own swap rules flag all of them. The short hand-written rule does too.
- **No maintainer has confirmed them.** A maintainer has written that blocks of this kind happen to work when swapped, so
  these are wrong descriptions, not proven hardware failures.

Method and evidence: [experiment 3](docs/EXPERIMENTS.md#3-are-the-places-that-the-swap-rule-flags-in-current-linux-real-mistakes).

## Quick start

Needs Python 3.11 or newer and Git.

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

Try it. **No API key is needed**, and Linux is only read:

```sh
python -m siliconscout.swap_rule ../linux/arch/arm64/boot/dts/qcom   # list the suspicious places
python -m siliconscout.ontology ../linux build/ontology.ttl          # build the graph
python -m siliconscout.evaluate score ../linux                       # re-score the saved answers
python -m siliconscout.evaluate rules ../linux                       # which learned rules are usable
```

<details>
<summary><b>Run the agents (needs a free Gemini key)</b></summary>

Put `GEMINI_API_KEY=...` and `GEMINI_MODEL=gemini-3.5-flash-lite` in a file named `.env`, then build the graph as above.

```sh
python -m siliconscout.agents case01 --limit 3   # starts the MCP server itself
python -m siliconscout.evaluate learn 1          # Scout on each teach case
python -m siliconscout.evaluate plain 1          # the plain LLM on each test case
```

Gemini's free tier has a daily limit, and Google may use what is sent to it to improve its products. The agents only send
public Linux data. Without `GEMINI_MODEL` they use `gemini-3.8-flash`, which allowed 20 requests a day when we ran it.

</details>

## Project layout

| Path | What is there |
|---|---|
| `siliconscout/` | Board reader, ontology, MCP server, agents, scoring |
| `golden/` | 20 power supply mistakes from real Linux commits: 5 to learn from, 15 to score on |
| `evaluation/` | Saved LLM answers and the results table |
| `tests/` | pytest tests |
| `docs/` | [Architecture](docs/ARCHITECTURE.md), [experiments](docs/EXPERIMENTS.md), [design decisions](docs/DECISIONS.md) |

## Limits

- **Small test.** 15 cases and 3 runs are few, and five of the cases are the same kind of swap.
- **Reviewed from summaries.** The owner approved all 20 cases from a summary of the Linux files, not from tests on real
  hardware, and noted five as weak: four of the 15 and one of the five to learn from (`golden/review.csv`).
- **Scoring quirks.** No system can find case18, so the most anyone can score is 14. case06 has two broken blocks but
  counts as found when a system names only one, so its score is generous.
- **Not a clean test.** The answers were seen while the scoring was built
  ([decision 5](docs/DECISIONS.md#5-test-answers-were-seen-while-building)).
- **A prototype.** It learns power supply mistakes only, and a person has to check what it flags.

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the Linux files: files in `golden/files` come from the
Linux kernel and keep the licence stated at the top of each file.
