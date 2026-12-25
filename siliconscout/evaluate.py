"""Score the validator, the hand-written rule, a plain LLM and SiliconScout on the golden `test` cases.

    python -m siliconscout.evaluate score ../linux      # no LLM: scores the saved answers, writes evaluation/results.md
    python -m siliconscout.evaluate rules ../linux      # no LLM: which learned rules are usable
    python -m siliconscout.evaluate learn 1             # Scout writes one rule per teach case, saved as run 1
    python -m siliconscout.evaluate plain 1             # the plain LLM reads each test board, saved as run 1

Each test board is rebuilt with its file from before the fix. The right answer is the part of the board that the fix
changed. LLM answers are saved in evaluation/runs.jsonl, so anyone can score them again without a key.
"""

import argparse
import asyncio
import json
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel
from rdflib import Graph

from siliconscout import agents, server
from siliconscout.bindings import Bindings
from siliconscout.dts import Board, Node, read_board
from siliconscout.ontology import BINDINGS, DTS, _add_board, build, files_of_test_cases
from siliconscout.swap_rule import included, load

ROOT = Path(__file__).parent.parent
RUNS = ROOT / "evaluation" / "runs.jsonl"
RESULTS = ROOT / "evaluation" / "results.md"
# Files that were renamed in Linux after some of the fixes.
RENAMED = {"x1e80100.dtsi": "hamoa.dtsi", "x1e80100-pmics.dtsi": "hamoa-pmics.dtsi"}

VALIDATOR = """SELECT ?source WHERE {
  ?board ss:name "BOARD" . ?block ss:onBoard ?board ; ss:enabled true ; ss:source ?source ; ss:ofType ?type .
  ?type ss:hasRule ?rule . ?rule ss:required true ; ss:name ?name .
  FILTER NOT EXISTS { ?block ss:hasSupply ?supply . ?supply ss:name ?name }
}"""
HAND_WRITTEN = """SELECT ?source WHERE {
  ?phy ss:name "vdda-phy" ; ss:source ?source ; ss:fedBy/ss:minimum/ss:microvolts ?phyVolts .
  ?block ss:hasSupply ?phy, ?pll ; ss:ofType/ss:compatible ?kind .
  ?pll ss:name "vdda-pll" ; ss:fedBy/ss:minimum/ss:microvolts ?pllVolts .
  FILTER(CONTAINS(?kind, "usb") && ?phyVolts > ?pllVolts)
}"""
PLAIN = """You find hardware description mistakes in Linux device tree files for Qualcomm boards.
You get mistakes that maintainers already fixed, and then one board file. The file may contain a similar mistake with a
power supply. Call Suspicious with the labels of the parts that are wrong, such as &abc for a part that starts with
"&abc {" or "abc: name {". List only parts that you believe are wrong. The list may be empty."""


class Suspicious(BaseModel):
    """Name the parts of the board file that contain a mistake."""

    parts: list[str]


@dataclass
class Case:
    id: str
    mistake: str
    evidence: str
    board: str
    before: Board
    after: Board
    truth: set[str]  # paths of the parts that the fix changed


def read_cases(golden: Path, role: str) -> list[dict]:
    rows = [json.loads(line) for line in (golden / "cases.jsonl").read_text(encoding="utf-8").splitlines()]
    return [row for row in rows if row["role"] == role]


def rebuild(linux: Path, golden: Path, role: str = "test") -> list[Case]:
    """Read each test board twice: with its file from before the fix and from after it. Linux itself is not touched."""
    cases = []
    texts = load(linux / DTS)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / "dts"
        shutil.copytree(linux / DTS, folder)
        for old, new in RENAMED.items():
            if (folder / new).exists():
                (folder / old).write_text(f'#include "{new}"\n')
        for row in read_cases(golden, role):
            name = next(n for n in sorted(texts) if n.endswith(".dts") and row["file"] in included(texts, n))
            boards = []
            for version in ("before", "after"):
                shutil.copy(golden / "files" / row["id"] / f"{version}_{row['file']}", folder / row["file"])
                boards.append(read_board(folder / name))
            shutil.copy(linux / DTS / row["file"], folder / row["file"])
            before, after = ({n.path: {k: p.value for k, p in n.props.items()} for n in b.root.walk()} for b in boards)
            truth = {path for path in before.keys() | after.keys() if before.get(path, {}) != after.get(path, {})}
            cases.append(Case(row["id"], row["mistake"], row["evidence_needed"], Path(name).stem, *boards, truth))
    return cases


def score(linux: Path, golden: Path, runs: list[dict]) -> list[dict]:
    """One row per system and run, with the result for each case."""
    cases = rebuild(linux, golden)
    graph, _ = build(linux, files_of_test_cases(golden / "cases.jsonl"))
    bindings = Bindings(linux / BINDINGS)
    taught = {row["id"]: row["mistake"] for row in read_cases(golden, "teach")}
    systems: dict[tuple[str, str], list[dict]] = {
        ("validator", ""): [{"rule": VALIDATOR}], ("hand-written rule", ""): [{"rule": HAND_WRITTEN}]}
    for run in runs:
        systems.setdefault((run["system"], run["run"]), []).append(run)
    table = [{"system": system, "run": run, "model": answers[0].get("model", ""), "cases": {}}
             for (system, run), answers in systems.items()]
    for case in cases:
        rules = [(i, answer["rule"]) for i, answers in enumerate(systems.values()) for answer in answers if "rule" in answer]
        flagged = _flag(case, [rule for _, rule in rules], graph, bindings)
        for i, ((system, _), answers) in enumerate(systems.items()):
            if system == "plain LLM":
                result = _score_plain(case, answers)
            else:
                pairs = [pair for (system_number, _), pair in zip(rules, flagged, strict=True) if system_number == i]
                learned = {taught.get(answer.get("case")) for answer in answers}
                result = _score_rules(case, pairs, system != "siliconscout" or case.mistake in learned)
            table[i]["cases"][case.id] = {"mistake": case.mistake, **result}
    return table


def check_rules(linux: Path, golden: Path, runs: list[dict]) -> list[dict]:
    """Whether each saved rule finds the `teach` case that it was learned from, without depending on a name."""
    cases = {case.id: case for case in rebuild(linux, golden, "teach")}
    # The teach boards are left out as well, because each one is added in its old and in its fixed version.
    hidden = files_of_test_cases(golden / "cases.jsonl") | {row["file"] for row in read_cases(golden, "teach")}
    graph, _ = build(linux, hidden)
    bindings = Bindings(linux / BINDINGS)
    table = []
    for run in (run for run in runs if run["system"] == "siliconscout"):
        case, rule = cases[run["case"]], run["rule"]
        if not rule:
            verdict = "no rule"
        else:
            [(before, after)] = _flag(case, [rule], graph, bindings)
            if before is None or after is None:
                verdict = "cannot run"
            elif server.depends_on_a_name(rule):
                verdict = "depends on a name"
            else:
                verdict = "usable" if case.truth & (before - after) else "does not find the fix"
        table.append({"run": run["run"], "case": case.id, "verdict": verdict})
    return table


def _flag(case: Case, rules: list[str], graph: Graph, bindings: Bindings) -> list[tuple]:
    """For each rule, the parts of the board that it flags before and after the fix. None if it could not run."""
    versions = []
    for board in (case.before, case.after):
        extra = Graph()
        _add_board(extra, case.board, board, bindings, Counter())
        new = set(extra) - set(graph)
        for fact in new:
            graph.add(fact)
        versions.append([_run(rule, case.board, board, graph) for rule in rules])
        for fact in new:
            graph.remove(fact)
    return list(zip(*versions, strict=True))


def _run(rule: str, name: str, board: Board, graph: Graph) -> set[str] | None:
    """The parts of this board that a rule flags. None means that the rule could not run."""
    if not rule:
        return set()
    try:
        sources = {row.get("source") for row in server.select(rule.replace("BOARD", name), "source", graph)}
    except ToolError:
        return None

    def lines(node: Node) -> set[str]:
        return {f"{DTS}/{source}" for source in (node.source, *(prop.source for prop in node.props.values()))}
    return {node.path for node in board.root.walk() if lines(node) & sources}


def _score_rules(case: Case, pairs: list, learned: bool) -> dict:
    worked = [(before, after) for before, after in pairs if before is not None and after is not None]
    # A rule that still flags the part after the fix did not find the mistake.
    found = any(case.truth & (before - after) for before, after in worked)
    others = len(set().union(*(before for before, _ in worked)) - case.truth)
    return {"result": _cause(case, found, learned, failed=len(worked) < len(pairs)), "others": others}


def _score_plain(case: Case, answers: list[dict]) -> dict:
    labels = {name.strip().strip("&:") for a in answers if a["case"] == case.id for name in a["parts"]}
    right = {name for node in case.before.root.walk() if node.path in case.truth for name in (*node.labels, node.name)}
    asked = any(a["case"] == case.id for a in answers)
    return {"result": _cause(case, bool(labels & right), learned=True, failed=not asked), "others": len(labels - right)}


def _cause(case: Case, found: bool, learned: bool, failed: bool) -> str:
    if found:
        return "found"
    if not case.truth or case.evidence == "outside_document":
        return "data"  # the mistake, or what is needed to see it, is not in the files
    if not learned:
        return "not learned"
    return "tool" if failed else "agent"


def report(table: list[dict]) -> str:
    kinds = sorted({case["mistake"] for row in table for case in row["cases"].values()})
    titles = [row["system"] + (f", run {row['run']}" if row["run"] else "") for row in table]
    lines = ["# Results on the golden test cases", "",
             "Written by `python -m siliconscout.evaluate score`. Do not edit.", "",
             f"| System | {' | '.join(kinds)} | All | Other parts flagged |", f"|---|{'---|' * (len(kinds) + 2)}"]
    for title, row in zip(titles, table, strict=True):
        cells = []
        for kind in (*kinds, None):
            results = [c["result"] for c in row["cases"].values() if kind in (None, c["mistake"])]
            cells.append(f"{results.count('found')} of {len(results)}")
        others = sum(case["others"] for case in row["cases"].values())
        lines.append(f"| {title} | {' | '.join(cells[:-1])} | **{cells[-1]}** | {others} |")
    lines += ["", "Other parts flagged: parts of the test boards that the fix did not change. They were not checked, so they",
              "can be false alarms or other mistakes.", "", "## Each case", "",
              f"| Case | Mistake | {' | '.join(titles)} |", f"|---|---|{'---|' * len(titles)}"]
    for case_id, case in table[0]["cases"].items():
        results = " | ".join(row["cases"][case_id]["result"] for row in table)
        lines.append(f"| {case_id} | {case['mistake']} | {results} |")
    lines += ["", "- **found**: it flags the part that the maintainer fixed, and a rule no longer flags it after the fix.",
              "- **data**: missed, and the mistake or its evidence is not in the files.",
              "- **tool**: missed, because a query failed or an answer is missing.",
              "- **not learned**: missed, and this run has no rule from a teach case with this kind of mistake.",
              "- **agent**: missed, although the evidence was there. For the validator and the hand-written rule: not covered.",
              "", "Models: " + (", ".join(f"{t} = {r['model']}" for t, r in zip(titles, table, strict=True) if r["model"])
                                or "none"), ""]
    return "\n".join(lines)


def read_runs(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _save(path: Path, row: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    # "-dirty" means that the code had changes that were not committed. Saved answers do not count as code.
    commit, changes = (subprocess.run(["git", *command], cwd=ROOT, capture_output=True, text=True, check=True).stdout
                       for command in (["rev-parse", "--short", "HEAD"], ["status", "--porcelain", "siliconscout"]))
    commit = commit.strip() + ("-dirty" if changes else "")
    row = {**row, "date": datetime.now().astimezone().isoformat(timespec="seconds"), "commit": commit,
           "settings": {"max_steps": agents.MAX_STEPS}}
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(row) + "\n")


def _open_cases(golden: Path, role: str, system: str, run: str, saved: Path) -> list[dict]:
    """The cases that this run has no answer for yet, so a stopped run can continue."""
    done = {r["case"] for r in read_runs(saved) if (r["system"], r["run"]) == (system, run)}
    return [case for case in read_cases(golden, role) if case["id"] not in done]


async def learn(model, model_name: str, mcp_server, golden: Path, run: str, saved: Path) -> None:
    async with Client(mcp_server) as client:
        graph = await agents.build_graph(model, client)
        for case in _open_cases(golden, "teach", "siliconscout", run, saved):
            result = await graph.ainvoke({"case_id": case["id"], "limit": 0})
            _save(saved, {"system": "siliconscout", "run": run, "model": model_name, "case": case["id"],
                          "rule": result["rule"]})


async def ask_plain_llm(model, model_name: str, golden: Path, run: str, saved: Path) -> None:
    """One question per test case. It gets the file from before the fix, never the fixed one or the case details."""
    fixes = json.dumps(read_cases(golden, "teach"))
    bound = model.bind_tools([Suspicious])
    for case in _open_cases(golden, "test", "plain LLM", run, saved):
        text = (golden / "files" / case["id"] / f"before_{case['file']}").read_text(encoding="utf-8")
        reply = await bound.ainvoke([SystemMessage(PLAIN), HumanMessage(f"Past fixes:\n{fixes}\n\nBoard file:\n{text}")])
        parts = [part for call in reply.tool_calls for part in Suspicious(**call["args"]).parts]
        _save(saved, {"system": "plain LLM", "run": run, "model": model_name, "case": case["id"], "parts": parts})


def main() -> None:
    parser = argparse.ArgumentParser(description="Score every system on the golden test cases.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("score", help="uses no LLM").add_argument("linux", type=Path)
    commands.add_parser("rules", help="uses no LLM").add_argument("linux", type=Path)
    for name in ("learn", "plain"):
        commands.add_parser(name, help="uses Gemini requests").add_argument("run", help="a name for this run, such as 1")
    args = parser.parse_args()
    golden = ROOT / "golden"
    if args.command == "score":
        RESULTS.parent.mkdir(exist_ok=True)
        RESULTS.write_text(report(score(args.linux, golden, read_runs(RUNS))), encoding="utf-8", newline="\n")
        print(RESULTS.read_text(encoding="utf-8"))
        return
    if args.command == "rules":
        for row in check_rules(args.linux, golden, read_runs(RUNS)):
            print(row["run"], row["case"], row["verdict"], sep="\t")
        return
    model, model_name = agents.gemini()
    if args.command == "learn":
        asyncio.run(learn(model, model_name, agents.SERVER, golden, args.run, RUNS))
    else:
        asyncio.run(ask_plain_llm(model, model_name, golden, args.run, RUNS))


if __name__ == "__main__":
    main()
