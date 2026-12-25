import asyncio
import json

import pytest
from conftest import BOARD
from langchain_core.messages import AIMessage
from test_agents import RULE, ScriptedModel, use

from siliconscout import evaluate, server
from siliconscout.ontology import DTS

FIXED = BOARD.replace("{name}", "one")
BROKEN = FIXED.replace("\tvdda-phy-supply = <&vreg_l3>;\n", "")
PHY = "/soc@0/phy@100"
MISSING = """SELECT ?source WHERE { ?b a ss:Block ; ss:enabled true ; ss:label "usb_phy" ; ss:source ?source .
    FILTER NOT EXISTS { ?b ss:hasSupply ?s } }"""


@pytest.fixture
def golden(linux, tmp_path):
    folder = tmp_path / "golden"
    for case, before in (("case01", FIXED), ("case02", BROKEN), ("case03", FIXED)):
        (folder / "files" / case).mkdir(parents=True)
        (folder / "files" / case / "before_one.dts").write_text(before)
        (folder / "files" / case / "after_one.dts").write_text(FIXED)
    rows = [{"id": "case01", "role": "teach", "file": "two.dts", "mistake": "missing_supply", "evidence_needed": "binding"},
            {"id": "case02", "role": "test", "file": "one.dts", "mistake": "missing_supply", "evidence_needed": "binding"},
            {"id": "case03", "role": "test", "file": "one.dts", "mistake": "wrong_rail", "evidence_needed": "binding"}]
    (folder / "cases.jsonl").write_text("\n".join(map(json.dumps, rows)))
    return folder


def scores(linux, golden, *runs):
    return {(row["system"], row["run"]): row["cases"] for row in evaluate.score(linux, golden, list(runs))}


def test_the_changed_part_of_the_board_is_the_right_answer(linux, golden):
    case02, case03 = evaluate.rebuild(linux, golden)
    assert case02.truth == {PHY}
    assert case03.truth == set()  # the old and new file give the same board


def test_the_validator_finds_a_missing_supply(linux, golden):
    result = scores(linux, golden)["validator", ""]
    assert result["case02"]["result"] == "found"
    assert result["case03"]["result"] == "data"


def test_a_learned_rule_is_scored_and_runs_are_kept_apart(linux, golden):
    good = {"system": "siliconscout", "run": "1", "case": "case01", "rule": MISSING}
    useless = {"system": "siliconscout", "run": "2", "case": "case01", "rule": RULE}
    result = scores(linux, golden, good, useless)
    assert result["siliconscout", "1"]["case02"]["result"] == "found"
    assert result["siliconscout", "2"]["case02"]["result"] == "agent"


def test_a_rule_that_still_flags_the_fixed_board_did_not_find_the_mistake(linux, golden):
    every_block = "SELECT ?source WHERE { ?b a ss:Block ; ss:source ?source }"
    run = {"system": "siliconscout", "run": "1", "case": "case01", "rule": every_block}
    assert scores(linux, golden, run)["siliconscout", "1"]["case02"]["result"] == "agent"


def test_a_broken_rule_is_a_tool_failure_and_an_untaught_mistake_is_said_so(linux, golden):
    broken = {"system": "siliconscout", "run": "1", "case": "case01", "rule": "SELECT nonsense"}
    assert scores(linux, golden, broken)["siliconscout", "1"]["case02"]["result"] == "tool"
    rows = (golden / "cases.jsonl").read_text().replace('"mistake": "missing_supply"', '"mistake": "swapped_supplies"', 1)
    (golden / "cases.jsonl").write_text(rows)
    assert scores(linux, golden, broken)["siliconscout", "1"]["case02"]["result"] == "not learned"


def test_evidence_outside_the_files_is_a_data_failure_unless_it_was_found(linux, golden):
    text = (golden / "cases.jsonl").read_text().replace('"binding"', '"outside_document"')
    (golden / "cases.jsonl").write_text(text)
    useless = {"system": "siliconscout", "run": "1", "case": "case01", "rule": RULE}
    result = scores(linux, golden, useless)
    assert result["siliconscout", "1"]["case02"]["result"] == "data"
    assert result["validator", ""]["case02"]["result"] == "found"


def test_a_plain_llm_answer_is_scored_by_label(linux, golden):
    right = {"system": "plain LLM", "run": "1", "case": "case02", "parts": ["&usb_phy", "vreg_l3"]}
    wrong = {"system": "plain LLM", "run": "2", "case": "case02", "parts": ["&vreg_l3"]}
    result = scores(linux, golden, right, wrong)
    assert result["plain LLM", "1"]["case02"] == {"mistake": "missing_supply", "result": "found", "others": 1}
    assert result["plain LLM", "2"]["case02"] == {"mistake": "missing_supply", "result": "agent", "others": 1}


def test_the_plain_llm_never_sees_the_answer(golden, tmp_path):
    saved = tmp_path / "runs.jsonl"
    model = ScriptedModel(responses=[use("Suspicious", parts=["&usb_phy"]), AIMessage("nothing")], offered=[], prompts=[])
    asyncio.run(evaluate.ask_plain_llm(model, "m", golden, "1", saved))
    rows = evaluate.read_runs(saved)
    assert [(r["case"], r["parts"]) for r in rows] == [("case02", ["&usb_phy"]), ("case03", [])]
    first = str(model.prompts[0])
    assert "&usb_phy {" in first and "case01" in first
    assert "vdda-phy-supply = <&vreg_l3>" not in first and "case02" not in first
    asyncio.run(evaluate.ask_plain_llm(model, "m", golden, "1", saved))
    assert len(model.prompts) == 2  # answers that are already saved are not asked again


def test_learning_saves_one_rule_per_teach_case(graph_file, golden, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "GOLDEN", golden / "cases.jsonl")
    (golden / "cases.jsonl").write_text((golden / "cases.jsonl").read_text().replace("one.dts", "none.dts"))
    saved = tmp_path / "runs.jsonl"
    model = ScriptedModel(responses=[use("run_rule", sparql=RULE), AIMessage("done")], offered=[], prompts=[])
    asyncio.run(evaluate.learn(model, "m", server.mcp, golden, "1", saved))
    assert [(r["case"], r["rule"]) for r in evaluate.read_runs(saved)] == [("case01", RULE)]


def test_the_report_counts_and_explains(linux, golden):
    run = {"system": "siliconscout", "run": "1", "case": "case01", "rule": MISSING, "model": "m"}
    text = evaluate.report(evaluate.score(linux, golden, [run]))
    assert "| siliconscout, run 1 | 1 of 1 | 0 of 1 | **1 of 2** |" in text
    assert "| case03 | wrong_rail | data | data | data |" in text
    assert DTS not in text


def test_every_saved_run_says_when_and_with_what_it_was_made(tmp_path):
    saved = tmp_path / "runs.jsonl"
    evaluate._save(saved, {"system": "plain LLM"})
    row = evaluate.read_runs(saved)[0]
    assert row["system"] == "plain LLM" and row["settings"] == {"max_steps": 10}
    assert row["date"].startswith("20") and len(row["commit"].split("-")[0]) >= 7


def test_a_saved_rule_is_usable_only_if_it_finds_its_own_case_without_a_name(linux, golden):
    text = (golden / "cases.jsonl").read_text().replace('"case01", "role": "teach", "file": "two.dts"',
                                                        '"case01", "role": "teach", "file": "one.dts"')
    (golden / "cases.jsonl").write_text(text)
    (golden / "files" / "case01" / "before_one.dts").write_text(BROKEN)
    general = MISSING.replace('ss:label "usb_phy"', "ss:ofType/ss:hasRule/ss:required true")
    every = "SELECT ?source WHERE { ?b a ss:Block ; ss:source ?source }"
    rules = {"1": general, "2": MISSING, "3": "", "4": every, "5": "SELECT nonsense"}
    runs = [{"system": "siliconscout", "run": run, "case": "case01", "rule": rule} for run, rule in rules.items()]
    verdicts = {row["run"]: row["verdict"] for row in evaluate.check_rules(linux, golden, runs)}
    assert verdicts == {"1": "usable", "2": "depends on a name", "3": "no rule", "4": "does not find the fix",
                        "5": "cannot run"}
