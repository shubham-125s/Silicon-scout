"""Experiments 5 to 7: Scout with and without a deadline for its first rule, and a plain LLM that writes one rule.

    python -m siliconscout.evaluate_scout run gemini              # free requests; continues where it stopped
    python -m siliconscout.evaluate_scout run bedrock             # costs money, stops at LIMITS dollars
    python -m siliconscout.evaluate_scout run empty               # experiment 7, also on Bedrock
    python -m siliconscout.evaluate_scout score gemini ../linux   # uses no LLM

The Scout of experiments 5 and 6 did not know the change of experiment 7. Run those from commits c90235e and a3c9220.
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel

from siliconscout.agents import MAX_STEPS, ROOT, SERVER, last_rule, read_env
from siliconscout.evaluate import HAND_WRITTEN, check_rules, read_runs
from siliconscout.ontology import DTS
from siliconscout.server import SCHEMA, depends_on_a_name, select
from siliconscout.team import RULE_BY, THINKING, assemble, commit, new_folder, team_model

RUNS = {"gemini": ROOT / "evaluation" / "scout_runs.jsonl", "bedrock": ROOT / "evaluation" / "scout_runs_bedrock.jsonl",
        "empty": ROOT / "evaluation" / "scout_runs_empty.jsonl"}
PRICE = (0.62, 1.85)  # dollars per million input and output tokens, DeepSeek V3.2 in us-east-1, read 27 December 2026
LIMITS = {"gemini": None, "bedrock": 5.0, "empty": 1.0}  # dollars for all runs of an experiment together
MISTAKE = f"{DTS}/lemans-evk.dts:1256"
PLAN = [(system, "case01", run) for run in range(1, 9) for system in ("old", "new", "plain LLM")]
PLAN += [(system, case, run) for run in (1, 2) for case in ("case07", "case17") for system in ("old", "new")]
CHANGED = "empty rules do not count"
PLANS = {"gemini": PLAN, "bedrock": PLAN, "empty": [(CHANGED, "case01", run) for run in range(1, 9)] + [
    (CHANGED, case, run) for run in (1, 2) for case in ("case07", "case17")]}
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


def bedrock():
    """DeepSeek V3.2 through Amazon Bedrock, which AWS bills. Never the default: the rest of the project is free."""
    read_env(ROOT / ".env")
    if not os.environ.get("BEDROCK_API_KEY"):
        sys.exit("No BEDROCK_API_KEY. Put BEDROCK_API_KEY=... in .env")
    from langchain_openai import ChatOpenAI  # only needed here

    name = "deepseek.v3.2"
    url = os.environ.get("BEDROCK_BASE_URL", "https://bedrock-mantle.us-east-1.api.aws/v1")
    return ChatOpenAI(model=name, base_url=url, api_key=os.environ["BEDROCK_API_KEY"], timeout=180, max_retries=4,
                      max_tokens=8000, use_responses_api=False), name


def dollars(rows: list[dict]) -> float:
    return sum(row["tokens"].get(kind, 0) * price for row in rows
               for kind, price in zip(("input_tokens", "output_tokens"), PRICE, strict=True)) / 1e6


def next_runs(rows: list[dict], limit: float | None, plan: list = PLAN) -> list[tuple]:
    """The runs of the plan that are missing, or none if the money is spent."""
    if limit is not None and dollars(rows) >= limit:
        return []
    done = {(row["system"], row["case"], row["run"]) for row in rows}
    return [planned for planned in plan if planned not in done]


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


async def run(provider: str) -> None:
    model, name = team_model() if provider == "gemini" else bedrock()
    limit, thinking = LIMITS[provider], THINKING if provider == "gemini" else None
    saved = RUNS[provider]
    async with Client(SERVER) as reader:
        parts = (await reader.call_tool("past_fixes", {})).content
        cases = {case["id"]: case for part in parts if (case := json.loads(part.text))}
        while todo := next_runs(read_runs(saved), limit, PLANS[provider]):
            system, case, number = todo[0]
            row = {"system": system, "case": case, "run": number, "model": name, "commit": commit(),
                   "date": datetime.now().astimezone().isoformat(timespec="seconds")}
            if system == "plain LLM":
                reply = await model.bind_tools([Rule]).ainvoke([SystemMessage(PLAIN), HumanMessage(json.dumps(cases[case]))])
                rule = reply.tool_calls[0]["args"].get("sparql", "") if reply.tool_calls else ""
                row |= {"settings": {"max_steps": 1, "thinking": thinking}, "tokens": dict(reply.usage_metadata or {})}
            else:
                rule_by = None if system == "old" else RULE_BY
                folder = new_folder(f"{system}-{case}", ROOT / "build" / "scout_runs")
                crew = await assemble(model, name, [reader], folder, InMemorySaver())
                messages = await crew.learn(cases[case], rule_by)
                rule, _ = last_rule(messages)
                row |= {"settings": {"max_steps": MAX_STEPS, "thinking": thinking, "rule_by": rule_by},
                        "first_rule": first_rule(messages), "tokens": dict(crew.tokens), "records": folder.name}
            with saved.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(row | {"rule": rule}) + "\n")
            print(system, case, number, "first rule at reply", row.get("first_rule"),
                  f"${dollars(read_runs(saved)):.2f}" if limit else "", flush=True)


def score(provider: str, linux: Path) -> None:
    """Prints each run as soon as it is scored. Usable, as in experiment 2, is only measured where the plan asks for it."""
    rows = read_runs(RUNS[provider])
    known, _ = places(HAND_WRITTEN)
    for row in (row for row in rows if row["case"] == "case01"):
        found, problem = places(row["rule"])
        print(row["system"], row["run"], f"first rule {row.get('first_rule')}", f"flags lemans-evk {MISTAKE in found}",
              f"known {len(found & known)}/{len(known)}", f"all {len(found)}", problem[:80], sep=" | ", flush=True)
    others = [row | {"system": "siliconscout"} for row in rows if row["case"] != "case01"]
    for row, own in zip([row for row in rows if row["case"] != "case01"], check_rules(linux, ROOT / "golden", others), strict=True):
        print(row["system"], row["case"], row["run"], f"first rule {row.get('first_rule')}", own["verdict"], sep=" | ")


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiments 5 to 7, see docs/EXPERIMENTS.md.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "score"):
        commands.add_parser(name).add_argument("provider", choices=RUNS)
    commands.choices["score"].add_argument("linux", type=Path)
    args = parser.parse_args()
    asyncio.run(run(args.provider)) if args.command == "run" else score(args.provider, args.linux)


if __name__ == "__main__":
    main()
