import json
import re
from pathlib import Path

from siliconscout import demo
from siliconscout.guard import ALLOWED

DOCS = Path(__file__).parents[1] / "docs"


def step(name, time, agent, event="end", **more):
    return {"event": event, "name": name, "time": time, "seconds": 1, "attributes": {"gen_ai.agent.name": agent, **more}}


def tool(name, time, agent, args, result, decision="allow"):
    return step(f"execute_tool {name}", time, agent, **{
        "gen_ai.tool.name": name, "tool.arguments": json.dumps(args), "tool.result": json.dumps(result),
        "guard.decision": decision, "guard.reason": "because", "tool.worked": True})


def test_steps_say_what_each_agent_did_in_plain_words():
    found = demo.steps([
        step("invoke_agent Scout", 10, "Scout", event="start"),
        tool("run_rule", 12, "Scout", {"sparql": "SELECT ?source"}, {"places": 27, "findings": []}),
        tool("read_lines", 13, "Skeptic", {"file": "a.dts", "first": 3, "last": 9}, {"lines": []}),
    ])
    assert [s["t"] for s in found] == [0, 2, 3]
    assert found[1]["text"] == "runs its rule on every board: 27 places flagged" and found[1]["code"] == "SELECT ?source"
    assert found[2]["text"] == "reads a.dts, lines 3 to 9"


def test_the_edit_and_the_patch_message_are_held_back():
    answer = json.dumps({"subject": "Fix it", "body": "swap vreg_one", "fixes": "abc"})
    checks = json.dumps([{"name": "Nothing else changed", "result": "pass", "detail": "<&vreg_one> to <&vreg_two>"}])
    text = json.dumps(demo.steps([
        tool("edit_copy", 1, "Fixer", {"new": "vdda-phy-supply = <&vreg_two>;", "old": "x"}, {"diff": "+vreg_two"}),
        step("invoke_agent Fixer", 2, "Fixer", **{"agent.answer": answer}),
        step("invoke_agent Tester", 3, "Tester", **{"agent.answer": checks}),
        tool("save_patch", 4, "Publisher", {"patch": "+vreg_two"}, "Stopped", "ask"),
    ]))
    assert "vreg" not in text and "Fix it" not in text and "Nothing else changed" in text


def test_the_guard_answers_come_from_the_real_guard():
    found = demo.guard_answers()
    allowed = {(a["agent"], a["tool"]) for a in found["calls"] if a["action"] != "block"}
    assert allowed == {(agent, name) for agent, names in ALLOWED.items() for name in names}
    assert {a["action"] for a in found["attacks"]} == {"allow", "block", "ask"}


def test_the_published_page_is_up_to_date_and_holds_the_patch_back():
    text = (DOCS / "demo.js").read_text(encoding="utf-8")
    data = json.loads(text.removeprefix("const DEMO = ").rstrip().removesuffix(";"))
    assert data["guard"] == json.loads(json.dumps(demo.guard_answers()))
    assert not re.search(r"vreg_|Subject:|diff --git|D:\\\\|Users", text)
    assert len(data["boards"]) == data["facts"]["boards"] and any(b["flagged"] for b in data["boards"])
    page = (DOCS / "index.html").read_text(encoding="utf-8")
    assert 'src="demo.js"' in page and not re.search(r'(src|href)="https?://(?!github\.com)', page)
