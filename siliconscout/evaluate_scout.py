"""Experiment 5: Scout with and without a deadline for its first rule, and a plain LLM that writes one rule.

    python -m siliconscout.evaluate_scout run                 # uses free Gemini requests; continues where it stopped
    python -m siliconscout.evaluate_scout score ../linux      # uses no LLM
"""

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from siliconscout.agents import MAX_STEPS, ROOT, SERVER, last_rule
from siliconscout.evaluate import HAND_WRITTEN, check_rules, read_runs
from siliconscout.ontology import DTS
from siliconscout.server import SCHEMA, depends_on_a_name, select
from siliconscout.team import RULE_BY, THINKING, assemble, commit, new_folder, team_model

RUNS = ROOT / "evaluation" / "scout_runs.jsonl"
MISTAKE = f"{DTS}/lemans-evk.dts:1256"
PLAN = [(system, "case01", run) for run in range(1, 9) for system in ("old", "new", "plain LLM")]
PLAN += [(system, case, run) for run in (1, 2) for case in ("case07", "case17") for system in ("old", "new")]
PLAIN = f"""You find hardware description mistakes in Linux device tree files for Qualcomm boards.
You get one mistake that a maintainer already fixed. Write a rule, a SPARQL SELECT that returns ?source, the file and line
of the suspicious setting, which finds the same kind of mistake on other boards. It should match the cause of the mistake,
not one board's names, and it should not match correct boards. The ss: prefix is set and voltages are in microvolts.
Call Rule with it. You have one reply and no other tools.

Vocabulary of the graph:
{SCHEMA}"""


class Rule(BaseModel):
    """Give your rule."""

    sparql: str


def first_rule(messages: list) -> int | None:
    """The reply in which Scout first tried a rule."""
    replies = [message for message in messages if isinstance(message, AIMessage)]
    return next((n for n, reply in enumerate(replies, 1) if any(c["name"] == "run_rule" for c in reply.tool_calls)), None)


def places(rule: str) -> tuple[set[str], str]:
    """What a rule flags on the boards of the graph, or why it does not count."""
    if not rule:
        return set(), "no rule"
    try:
        found = {row.get("source") for row in select(rule, "source")}
    except ToolError as error:
        return set(), str(error)
    return (set(), "depends on a name") if depends_on_a_name(rule) else (found, "")


async def run() -> None:
    model, name = team_model()
    async with Client(SERVER) as reader:
        parts = (await reader.call_tool("past_fixes", {})).content
        cases = {case["id"]: case for part in parts if (case := json.loads(part.text))}
        for system, case, number in PLAN:
            if any((r["system"], r["case"], r["run"]) == (system, case, number) for r in read_runs(RUNS)):
                continue
            row = {"system": system, "case": case, "run": number, "model": name, "commit": commit(),
                   "date": datetime.now().astimezone().isoformat(timespec="seconds")}
            if system == "plain LLM":
                reply = await model.bind_tools([Rule]).ainvoke([SystemMessage(PLAIN), HumanMessage(json.dumps(cases[case]))])
                rule = reply.tool_calls[0]["args"].get("sparql", "") if reply.tool_calls else ""
                row |= {"settings": {"max_steps": 1, "thinking": THINKING}, "tokens": dict(reply.usage_metadata or {})}
            else:
                rule_by = RULE_BY if system == "new" else None
                folder = new_folder(f"{system}-{case}", ROOT / "build" / "scout_runs")
                crew = await assemble(model, name, [reader], folder, InMemorySaver())
                messages = await crew.learn(cases[case], rule_by)
                rule, _ = last_rule(messages)
                row |= {"settings": {"max_steps": MAX_STEPS, "thinking": THINKING, "rule_by": rule_by},
                        "first_rule": first_rule(messages), "tokens": dict(crew.tokens), "records": folder.name}
            with RUNS.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(row | {"rule": rule}) + "\n")
            print(system, case, number, "first rule at reply", row.get("first_rule"), flush=True)


def score(linux: Path) -> None:
    rows = read_runs(RUNS)
    known, _ = places(HAND_WRITTEN)
    usable = check_rules(linux, ROOT / "golden", [row | {"system": "siliconscout"} for row in rows])
    for row, own in zip(rows, usable, strict=True):
        found, problem = places(row["rule"])
        print(row["system"], row["case"], row["run"], f"first rule {row.get('first_rule')}",
              f"flags lemans-evk {MISTAKE in found}", f"known {len(found & known)}/{len(known)}", f"all {len(found)}",
              own["verdict"], problem[:80], sep=" | ")


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment 5, see docs/EXPERIMENTS.md.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run")
    commands.add_parser("score").add_argument("linux", type=Path)
    args = parser.parse_args()
    asyncio.run(run()) if args.command == "run" else score(args.linux)


if __name__ == "__main__":
    main()
