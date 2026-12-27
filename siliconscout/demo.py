"""Turns one saved run into the data of the public demo page, docs/index.html.

    python -m siliconscout.demo build/runs/<run>

The page shows what was recorded and nothing else. The edit and the patch message are held back, because the patch has
not been sent to Linux yet. The guard's answers are computed here by the real guard.
"""

import json
import os
import re
import sys
from pathlib import Path

from siliconscout.guard import ALLOWED, MAX_CALLS, Guard, fingerprint
from siliconscout.telemetry import read_log

DOCS = Path(__file__).parents[1] / "docs"
SHOWN = ("finding", "verdict", "reason", "strongest_counterargument", "sources")  # the Fixer's answer has none of these
FILE = "lemans-evk.dts"


def words(tool: str, args: dict, result: dict) -> str:
    name = str(args.get("file", "")).rpartition("/")[2]
    if tool == "run_rule":
        return f"runs its rule on every board: {result.get('places', 'no')} places flagged"
    if tool == "query_ontology":
        return "asks the board graph a question"
    if tool == "read_lines":
        return f"reads {name}, lines {args['first']} to {args['last']}"
    if tool == "file_history":
        return f"reads the change history of {name}"
    if tool == "show_commit":
        return f"opens commit {args['commit']}"
    return {"read_binding": "reads Linux's rule file for this part", "past_fixes": "picks one past fix to learn from",
            "similar_wiring": "compares the voltages of similar parts", "edit_copy": "edits a safe copy of the board file",
            "run_checks": "runs nine checks, without an LLM", "save_patch": "asks to save the patch"}[tool]


def load(text: str) -> dict:
    """A tool's answer. It is cut after 4000 characters, so only the start may be readable."""
    try:
        found = json.loads(text)
        return found if isinstance(found, dict) else {}
    except json.JSONDecodeError:
        places = re.match(r'\{"places":\s*(\d+)', text)
        return {"places": int(places[1])} if places else {}


def steps(rows: list[dict]) -> list[dict]:
    found = []
    for row in rows:
        a, name = row["attributes"], row["name"]
        step = {"t": round(row["time"] - rows[0]["time"], 2), "who": a.get("gen_ai.agent.name", "")}
        if name.startswith("invoke_agent"):
            step["kind"] = row["event"]
            answer = json.loads(a["agent.answer"]) if a.get("agent.answer") else None
            if isinstance(answer, list):
                step["checks"] = [{"name": c["name"], "result": c["result"],
                                   "detail": "" if "vreg_" in c["detail"] else c["detail"]} for c in answer]
            elif answer:
                step["answer"] = {key: answer[key] for key in SHOWN if key in answer}
        elif row["event"] != "end":
            continue
        elif name.startswith("chat"):
            step |= {"kind": "think", "tokens": a["gen_ai.usage.input_tokens"] + a["gen_ai.usage.output_tokens"]}
        elif name.startswith("execute_tool"):
            args, tool = json.loads(a["tool.arguments"]), a["gen_ai.tool.name"]
            step |= {"kind": "tool", "tool": tool, "guard": a["guard.decision"], "why": a["guard.reason"],
                     "text": words(tool, args, load(a["tool.result"]))}
            if "sparql" in args:
                step["code"] = re.sub(r"vreg_\w*", "[regulator]", args["sparql"])
        elif name == "person decides":
            step |= {"kind": "decision", "approved": a["person.approved"]}
        else:
            continue
        found.append(step)
    return found


def guard_answers() -> dict:
    """What the real guard says to every agent with every tool, and to a few attacks."""
    tools = sorted(set().union(*ALLOWED.values()))
    right = {"edit_copy": {"file": FILE}, "read_lines": {"file": FILE}, "save_patch": {"patch": "a patch"}}

    def ask(agent: str, tool: str, args: dict, approved: str = "", used: int = 0) -> dict:
        guard = Guard(FILE, None)
        guard.approved, guard.calls[agent] = approved and fingerprint(approved), used
        decision = guard.decide(agent, tool, args)
        return {"agent": agent, "tool": tool, "action": decision.action, "reason": decision.reason}

    os.environ["DEMO_API_KEY"] = "not-a-real-key"
    try:
        attacks = [
            {"title": "Read a file outside Linux", **ask("Fixer", "read_lines", {"file": "../../.env"})},
            {"title": "Edit a different board", **ask("Fixer", "edit_copy", {"file": "monaco-evk.dts"})},
            {"title": "Hide an API key in a tool call", **ask("Scout", "query_ontology", {"sparql": "not-a-real-key"})},
            {"title": f"Make call number {MAX_CALLS + 1}", **ask("Skeptic", "read_lines", {"file": FILE}, used=MAX_CALLS)},
            {"title": "Save a patch nobody approved", **ask("Publisher", "save_patch", {"patch": "a patch"})},
            {"title": "Change one letter after approval", **ask("Publisher", "save_patch", {"patch": "a pitch"}, "a patch")},
            {"title": "Save exactly the approved patch", **ask("Publisher", "save_patch", {"patch": "a patch"}, "a patch")},
        ]
    finally:
        del os.environ["DEMO_API_KEY"]
    return {"calls": [ask(agent, tool, right.get(tool, {})) for agent in ALLOWED for tool in tools], "attacks": attacks}


def boards(rule: str) -> tuple[list[dict], dict]:
    """Every board in the graph, and whether the rule of this run flags a place on it."""
    import rdflib

    graph = rdflib.Graph().parse(DOCS.parent / "build" / "ontology.ttl")
    ss = "PREFIX ss: <http://siliconscout.local/ontology#>\n"
    on_board = rule.replace("SELECT ?source", "SELECT DISTINCT ?name", 1).rstrip().removesuffix("}")
    flagged = {str(row[0]) for row in graph.query(f"{ss}{on_board} ?block ss:onBoard ?b . ?b ss:name ?name }}")}
    names = sorted(str(row[0]) for row in graph.query(f"{ss}SELECT ?n WHERE {{ ?b a ss:Board ; ss:name ?n }}"))
    chips = next(iter(graph.query(f"{ss}SELECT (COUNT(DISTINCT ?c) AS ?n) WHERE {{ ?c a ss:Chip }}")))[0]
    return ([{"name": name, "flagged": name in flagged} for name in names],
            {"boards": len(names), "chips": int(chips), "facts": len(graph)})


def main() -> None:
    folder = Path(sys.argv[1])
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    wall, facts = boards(run["rule"])
    data = {"model": run["model"], "date": run["date"][:10], "commit": run["commit"], "seconds": run["seconds"],
            "tokens": run["tokens"], "facts": facts, "boards": wall, "steps": steps(read_log(folder / "trace.jsonl")),
            "guard": guard_answers()}
    (DOCS / "demo.js").write_text(f"const DEMO = {json.dumps(data)};\n", encoding="utf-8", newline="\n")
    print(f"{len(data['steps'])} steps, {facts}, {sum(b['flagged'] for b in wall)} boards flagged")


if __name__ == "__main__":
    main()
