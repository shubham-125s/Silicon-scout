# SiliconScout

**AI agents learn a wiring mistake from one Linux fix, find it on other Qualcomm boards, and prepare a checked patch.
A person decides.**

[![ci](https://github.com/shubham-125s/Silicon-scout/actions/workflows/ci.yml/badge.svg)](https://github.com/shubham-125s/Silicon-scout/actions/workflows/ci.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

[![Animation of a real run: a rule scans 373 boards, agents investigate, checks run, a person decides](docs/banner.svg)](https://shubham-125s.github.io/Silicon-scout/)

### [▶ Play the interactive demo](https://shubham-125s.github.io/Silicon-scout/)

Replay a real run step by step, open any agent to read its evidence, make the final decision yourself, and try to break the
guard. Nothing to install.

Python · LangGraph · MCP · OpenTelemetry · RDF/OWL and SPARQL · Gemini · pytest · GitHub Actions

## Highlights

- **A real find.** It flags 17 places in 8 board files of current Linux where two power supplies look swapped, each backed by evidence.
- **From a flag to a patch.** The agents took one of them all the way to a patch that passes nine checks, Linux's own compiler and patch
  checker among them.
- **It knows when to stop.** Shown three correct places, the team left all three alone.
- **Every claim has a source.** File, line or commit. Code sends an answer back if its source was never read.
- **Agents cannot go around the rules.** A guard in plain code decides on every tool call of the patch team, and an approval counts
  for exactly one patch.
- **Everything can be replayed.** Each model call, tool call and decision is an OpenTelemetry record.

## The problem

Linux describes each circuit board in a *device tree* file, which says which power supply feeds which part.
A USB block needs a **low** voltage (about 0.88 V) on one input and a **higher** one (1.2 V) on the other.
On many boards the two were swapped. This is the accepted fix that the agents learn from
([`c0ea3b633988`](https://github.com/torvalds/linux/commit/c0ea3b6339881c2a5fff0830557b1279d9681036)):

```diff
-	vdda-phy-supply = <&vreg_l3e_1p2>;    /* 1.2 V: too high for this input */
-	vdda-pll-supply = <&vreg_l3f_0p88>;   /* 0.88 V */
+	vdda-phy-supply = <&vreg_l3f_0p88>;   /* 0.88 V */
+	vdda-pll-supply = <&vreg_l3e_1p2>;    /* 1.2 V */
```

The wrong version still compiles, so the mistake is easy to miss and to copy to the next board.

## How it works

```mermaid
flowchart LR
    F["One past fix"] --> S["Scout<br/>writes a rule"]
    S --> H["Hardware rules"] & B["Similar boards"] & C["Change history"]
    H & B & C --> K["Skeptic<br/>tries to refute it"]
    K --> X["Fixer<br/>edits a copy"]
    X --> T["Tester<br/>no LLM"]
    T -->|"failed: try again"| X
    T --> P["A person<br/>approves or rejects"]
```

1. **Read the boards.** 373 boards become one graph of 399,689 facts. Each supply keeps the file and line it came from.
2. **Learn.** Scout reads one fixed mistake and writes a rule as a SPARQL query. The rule runs on every board.
3. **Investigate.** Three agents work at the same time, each with its own source.
4. **Doubt.** The Skeptic tries to prove that the flagged place is correct. If it can, the run stops.
5. **Fix and test.** The Fixer edits a copy of the board file. Nine checks run without an LLM.
6. **Decide.** Nothing is saved as a finished patch before a person approves exactly that patch. **Nothing is ever sent to Linux.**

### The patch team

| Part | How it is done | Where |
|---|---|---|
| Agents | LangGraph: three in parallel, a loop between Fixer and Tester, a pause for the person | `team.py` |
| Tools | Two MCP servers: the board graph, and a workshop for files, history and checks | `server.py`, `workshop.py` |
| Data sources | Board files, binding rules, change history on GitHub, past fixes | |
| Skills | One `SKILL.md` for each agent of the patch team that uses an LLM | `skills/` |
| Guard | Allows, blocks or holds every tool call. The approval is tied to the SHA-256 of the patch | `guard.py` |
| Observability | OpenTelemetry records of every model call, tool call and decision, and pages that replay them | `telemetry.py`, `live.py`, `demo.py` |
| Evals | Written predictions, two baselines, failed runs kept | [experiments](docs/EXPERIMENTS.md) |

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Results

One board, `gemini-3.5-flash-lite` (a small, free model). Three runs on the mistake, and one on each correct place:

| | SiliconScout's team | Plain LLM, one question |
|---|---|---|
| Three correct places | **Left alone, 3 of 3** | Ignored the question and edited another part, 3 of 3 |
| The real mistake | Patch that passes all nine checks, 2 of 3 | Right two lines, 3 of 3 |
| Evidence | File, line and commit for each claim | None |

**What the team adds is evidence and safety.** For an easy two-line edit, a plain LLM is cheaper and just as good. On 15 past mistakes
SiliconScout found 8, 5 and 5 in three runs, and the plain LLM 5, 5 and 5, which is no clear win on such a small test.

I wrote down each prediction before its experiment and kept the runs that failed. That is how I know which part to improve next: Scout,
which does not always write a usable rule. All seven experiments: [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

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

**The patch team, with its live page.** Two checks use Linux's own `dtc` and `checkpatch.pl`
(`scripts/get_kernel_tools.sh`). Without them these checks say "not run", and the person who decides sees that.

```sh
python -m siliconscout.live                      # then open http://127.0.0.1:8017
python -m siliconscout.team lemans-evk.dts       # the same in the terminal
```

Gemini's free tier has a daily limit, and Google may use what is sent to it to improve its products. The agents only send
public Linux data. Without `GEMINI_MODEL` they use `gemini-3.8-flash`, which allowed 20 requests a day when we ran it.

</details>

## Project layout

| Path | What is there |
|---|---|
| `siliconscout/` | Board reader, ontology, two MCP servers, agents, guard, live page, scoring |
| `skills/` | What each agent of the patch team is told to do |
| `golden/` | 20 power supply mistakes from real Linux commits: 5 to learn from, 15 to score on |
| `evaluation/` | Saved LLM answers and the results table |
| `tests/` | pytest tests |
| `docs/` | The [demo page](docs/index.html), [architecture](docs/ARCHITECTURE.md), [experiments](docs/EXPERIMENTS.md), [design decisions](docs/DECISIONS.md) |

## Limits

It is a prototype that learns power supply mistakes only, tested on small samples and not on real hardware. A person has to check what it
flags. The full list is in [the limits of these results](docs/EXPERIMENTS.md#limits-of-these-results).

## Licence

The code is under the [MIT licence](LICENSE). It does not cover the Linux files: files in `golden/files` come from the
Linux kernel and keep the licence stated at the top of each file.
