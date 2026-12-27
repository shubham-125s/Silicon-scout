"""Experiment 4: the team and a plain LLM on the same places. Every run is added to evaluation/team_runs.jsonl.

    python -m siliconscout.evaluate_team team mistake 1
    python -m siliconscout.evaluate_team plain correct-1 1
"""

import argparse
import asyncio
import json
from datetime import datetime

from langchain_core.messages import HumanMessage, SystemMessage
from mcp import Client
from pydantic import BaseModel

from siliconscout.agents import ROOT, SERVER
from siliconscout.evaluate import read_runs
from siliconscout.ontology import DTS
from siliconscout.team import THINKING, commit, failed, new_folder, run_once, team_model, workshop_server
from siliconscout.workshop import LINUX

RUNS = ROOT / "evaluation" / "team_runs.jsonl"
FILE = "lemans-evk.dts"
PLACES = {  # chosen in docs/EXPERIMENTS.md before any run
    "mistake": f"{DTS}/{FILE}:1256",
    "correct-1": f"{DTS}/{FILE}:1175",
    "correct-2": f"{DTS}/{FILE}:849",
    "correct-3": f"{DTS}/{FILE}:1148",
}
PLAIN = """You check one suspicious place in a Linux device tree file for a Qualcomm board. You get one mistake that a
maintainer already fixed, the suspicious place and the whole board file. The suspicion can be wrong.
If the place is a mistake, give the smallest edit: old is the exact text that is replaced, with tabs, starting at the line
that opens the block, and new is the text to put there. Also give a patch message in Linux style. If it is correct, set
change to false."""


class Answer(BaseModel):
    """Give your answer about the suspicious place."""

    change: bool
    reason: str
    old: str = ""
    new: str = ""
    subject: str = ""
    body: str = ""


def saved_rule() -> str:
    """Scout's rule from run b1, for places where Scout is skipped."""
    return next(run["rule"] for run in read_runs(ROOT / "evaluation" / "runs.jsonl")
                if (run["system"], run["run"], run["case"]) == ("siliconscout", "b1", "case01"))


async def team(place: str) -> dict:
    given = ("", "") if place == "mistake" else (PLACES[place], saved_rule())
    _, folder = await run_once("case01", FILE, *given)
    row = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    return {key: row.get(key) for key in ("model", "commit", "settings", "outcome", "place", "rule", "reports",
                                          "challenge", "checks", "patch", "tries", "tokens", "seconds")}


async def plain(place: str) -> dict:
    """One question without tools. Its edit goes through the same checks as the team's."""
    model, name = team_model()
    async with Client(SERVER) as reader:
        parts = (await reader.call_tool("past_fixes", {})).content
    case = next(case for part in parts if (case := json.loads(part.text))["id"] == "case01")
    text = (LINUX / DTS / FILE).read_text(encoding="utf-8")
    reply = await model.bind_tools([Answer]).ainvoke([SystemMessage(PLAIN), HumanMessage(
        f"Past fix:\n{json.dumps(case)}\n\nSuspicious place: {PLACES[place]}\n\n{FILE}:\n{text}")])
    row = {"model": name, "commit": commit(), "settings": {"calls": 1, "thinking": THINKING}, "tokens": dict(reply.usage_metadata or {})}
    if not reply.tool_calls:
        return row | {"outcome": "no answer", "reason": reply.text}
    answer = Answer(**reply.tool_calls[0]["args"])
    row |= {"answer": answer.model_dump(), "outcome": "no change proposed"}
    if answer.change:
        async with Client(workshop_server(new_folder(FILE))) as maker:
            edit = await maker.call_tool("edit_copy", {"file": FILE, "old": answer.old, "new": answer.new})
            if edit.is_error:
                return row | {"outcome": "change proposed, but the edit does not fit", "problem": edit.content[0].text}
            done = await maker.call_tool("run_checks", {"source": PLACES[place], "rule": saved_rule(),
                                                        "subject": answer.subject, "body": answer.body})
            if done.is_error:
                return row | {"outcome": "change proposed, but the checks cannot run", "problem": done.content[0].text}
            result = json.loads(done.content[0].text)
        row |= result | {"outcome": "change proposed, checks failed" if failed(result["checks"]) else
                         "change proposed, all checks passed"}
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="Experiment 4. Uses free Gemini requests.")
    parser.add_argument("system", choices=["team", "plain"])
    parser.add_argument("place", choices=PLACES)
    parser.add_argument("run", help="a name for this run, such as 1")
    args = parser.parse_args()
    row = asyncio.run({"team": team, "plain": plain}[args.system](args.place))
    row = {"system": args.system, "place_kind": args.place, "run": args.run,
           "date": datetime.now().astimezone().isoformat(timespec="seconds"), **row}
    with RUNS.open("a", encoding="utf-8", newline="\n") as file:
        file.write(json.dumps(row) + "\n")
    print(args.system, args.place, args.run, "=>", row["outcome"])


if __name__ == "__main__":
    main()
