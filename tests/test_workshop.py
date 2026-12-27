import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from siliconscout import server, workshop
from siliconscout.ontology import DTS

PLACE = f"{DTS}/wrong.dts:9"
OLD = "\tvdda-phy-supply = <&vreg_l1>;\n\tvdda-pll-supply = <&vreg_l3>;"
NEW = "\tvdda-phy-supply = <&vreg_l3>;\n\tvdda-pll-supply = <&vreg_l1>;"
RULE = """SELECT ?source WHERE { ?b ss:hasSupply ?s1, ?s2 .
  ?s1 ss:name "vdda-phy" ; ss:source ?source ; ss:fedBy ?r1 . ?s2 ss:name "vdda-pll" ; ss:fedBy ?r2 .
  ?r1 ss:minimum ?m1 . ?m1 ss:microvolts ?v1 . ?r2 ss:minimum ?m2 . ?m2 ss:microvolts ?v2 . FILTER(?v1 > ?v2) }"""
BODY = "The vdda-phy supply gets 1.2V and vdda-pll 0.88V. Swap them, as on the first port of this board."


@pytest.fixture
def shop(swapped, tmp_path, monkeypatch):
    monkeypatch.setattr(workshop, "LINUX", swapped)
    monkeypatch.setattr(workshop, "RUN", tmp_path / "run")
    monkeypatch.setattr(workshop, "KERNEL", tmp_path / "no-kernel-tools")
    monkeypatch.setattr(workshop, "ask_github", lambda path: [])
    return swapped


def checks(subject="arm64: dts: qcom: wrong: Fix swapped supplies", body=BODY, fixes=""):
    result = workshop.run_checks(PLACE, RULE, subject, body, fixes)
    return result, {check["name"]: check["result"] for check in result["checks"]}


def test_similar_wiring_compares_the_same_two_supplies_everywhere(swapped):
    answer = server.similar_wiring(PLACE)
    assert answer["place"]["block"] == "idle" and answer["place"]["vdda-phy"]["volts"] == 1.2
    [first_port] = answer["same_board"]
    assert (first_port["block"], first_port["vdda-phy"]["volts"], first_port["vdda-pll"]["volts"]) == ("usb_phy", 0.88, 1.2)
    assert answer["how_others_do_it"] == {"vdda-phy lower than vdda-pll": 1, "vdda-phy higher than vdda-pll": 0, "equal": 0}


def test_similar_wiring_refuses_a_place_it_does_not_know(swapped):
    with pytest.raises(ToolError, match="No power supply"):
        server.similar_wiring(f"{DTS}/wrong.dts:1")


def test_reading_lines_gives_each_line_its_place(shop):
    lines = workshop.read_lines("wrong.dts", 9, 10)["lines"]
    assert lines[0] == {"source": PLACE, "text": "\tvdda-phy-supply = <&vreg_l1>;"}


def test_a_binding_is_found_by_its_compatible(shop):
    answer = workshop.read_binding("qcom,chip-usb-phy")
    assert answer["source"].endswith("phy.yaml") and "0.88V supply" in answer["text"]
    with pytest.raises(ToolError):
        workshop.read_binding("qcom,none")


def test_history_hides_the_answers_of_test_cases(shop, monkeypatch):
    commits = [{"sha": sha * 40, "commit": {"committer": {"date": "2026-08-05T00:00:00Z"}, "message": f"title {sha}\n\nwhy"}}
               for sha in "ab"]
    monkeypatch.setattr(workshop, "ask_github", lambda path: commits)
    monkeypatch.setattr(workshop, "answers_of_test_cases", lambda: {"b" * 40})
    answer = workshop.file_history("wrong.dts")
    assert answer["commits"] == [{"source": "commit " + "a" * 12, "date": "2026-08-05", "subject": "title a"}]
    assert answer["hidden"] == 1
    with pytest.raises(ToolError, match="hidden"):
        workshop.show_commit("b" * 12, "wrong.dts")


def test_a_long_change_is_shown_around_the_words_that_matter(shop, monkeypatch):
    lines = [f"+line {n}" for n in range(3000)]
    lines[2500] = "+&idle {"
    commit = {"commit": {"committer": {"date": "2026-07-02T00:00:00Z"}, "message": "Add"},
              "files": [{"filename": f"{DTS}/wrong.dts", "patch": "\n".join(lines)}]}
    monkeypatch.setattr(workshop, "ask_github", lambda path: commit)
    whole = workshop.show_commit("c" * 12, "wrong.dts")
    assert "&idle" not in whole["change"] and "is cut" in whole["change"]  # it must not look complete
    part = workshop.show_commit("c" * 12, "wrong.dts", "&idle")["change"]
    assert "&idle" in part and "+line 2505" in part and "+line 100\n" not in part
    assert "does not contain" in workshop.show_commit("c" * 12, "wrong.dts", "nothing")["change"]


def test_an_edit_changes_the_copy_and_never_linux(shop):
    before = (shop / DTS / "wrong.dts").read_bytes()
    answer = workshop.edit_copy("wrong.dts", OLD, NEW)
    assert "-\tvdda-phy-supply = <&vreg_l1>;" in answer["diff"]
    assert (shop / DTS / "wrong.dts").read_bytes() == before


def test_an_edit_must_match_exactly_one_place(shop):
    with pytest.raises(ToolError, match="2 places"):
        workshop.edit_copy("wrong.dts", 'status = "okay";', "")
    with pytest.raises(ToolError, match="0 places"):
        workshop.edit_copy("wrong.dts", "not there", "")


def test_a_second_try_starts_from_the_original_file(shop):
    workshop.edit_copy("wrong.dts", OLD, "")
    assert "+\tvdda-phy-supply = <&vreg_l3>;" in workshop.edit_copy("wrong.dts", OLD, NEW)["diff"]


def test_the_right_fix_passes_and_becomes_a_patch(shop):
    workshop.edit_copy("wrong.dts", OLD, NEW)
    result, found = checks()
    assert found["The mistake is gone"] == "pass" and found["Nothing else changed"] == "pass"
    assert found["Voltages in the message are real"] == "pass"
    assert found["Linux's compiler accepts it"] == "not run"  # never counted as passed
    assert "Subject: [PATCH] arm64: dts: qcom: wrong: Fix swapped supplies" in result["patch"]
    assert f"+++ b/{DTS}/wrong.dts" in result["patch"]


def test_a_fix_that_changes_another_part_fails(shop):
    text = OLD.replace("\t", "", 1)
    workshop.edit_copy("wrong.dts", f"&idle {{\n\t{text}\n\tstatus = \"okay\";", f"&idle {{\n{NEW}")
    _, found = checks()
    assert found["Nothing else changed"] == "fail"


def test_an_edit_that_leaves_the_mistake_fails(shop):
    workshop.edit_copy("wrong.dts", "vdda-pll-supply = <&vreg_l3>;", "vdda-pll-supply = <&vreg_s4>;")
    workshop.edit_copy("wrong.dts", OLD, OLD + " /* fine */")
    assert checks()[1]["The mistake is gone"] == "fail"


def test_invented_numbers_and_commits_in_the_message_fail(shop):
    workshop.edit_copy("wrong.dts", OLD, NEW)
    _, found = checks(body="It gets 1.8V. Commit 123456789abc said so.")
    assert found["Voltages in the message are real"] == "fail"
    assert found["Commits in the message exist"] == "fail"


def test_the_fixes_line_is_built_from_history_not_by_the_agent(shop, monkeypatch):
    sha = "a" * 40
    commit = {"sha": sha, "commit": {"committer": {"date": "2026-07-02T00:00:00Z"}, "message": "Add the port"}}
    change = commit | {"files": [{"filename": f"{DTS}/wrong.dts", "patch": "+\tvdda-phy-supply = <&vreg_l1>;"}]}
    monkeypatch.setattr(workshop, "ask_github", lambda path: [commit] if "?" in path else change)
    workshop.edit_copy("wrong.dts", OLD, NEW)
    result, found = checks(fixes=f"commit {sha[:12]}")
    assert f'Fixes: {sha[:12]} ("Add the port")' in result["patch"]
    assert found["Fixes names the change that caused it"] == "pass"
    assert checks(fixes="b" * 12)[1]["Commits in the message exist"] == "fail"
    assert checks()[1]["Fixes names the change that caused it"] == "fail"  # the Fixer has to try again


def test_a_long_message_is_wrapped_for_linux(shop):
    workshop.edit_copy("wrong.dts", OLD, NEW)
    result, _ = checks(body="word " * 60 + "\n\nsecond part")
    message = result["patch"].partition("\n---\n")[0]
    assert max(map(len, message.splitlines())) <= 75 and "\n\nsecond part" in message


def test_a_voltage_in_the_name_of_a_regulator_is_real(shop):
    board = shop / DTS / "wrong.dts"
    board.write_text(board.read_text() + "/ { vreg_l3_0p97: named { regulator-min-microvolt = <880000>; }; };\n")
    workshop.edit_copy("wrong.dts", OLD, NEW.replace("vreg_l3>", "vreg_l3_0p97>"))
    assert checks(body="It needs 0.97V.")[1]["Voltages in the message are real"] == "pass"


def test_agents_never_sign(shop):
    workshop.edit_copy("wrong.dts", OLD, NEW)
    _, found = checks(body=BODY + "\n\nSigned-off-by: Someone <a@example.org>")
    assert found["Left for a person to sign"] == "fail"


def test_checks_without_an_edit_are_refused(shop):
    with pytest.raises(ToolError, match="Nothing was changed"):
        checks()


def test_a_saved_patch_stays_in_the_run_folder(shop):
    path = workshop.save_patch("text\n")["saved"]
    assert (workshop.RUN / "approved.patch").read_text() == "text\n" and "approved.patch" in path


def test_the_whole_result_is_plain_json(shop):
    workshop.edit_copy("wrong.dts", OLD, NEW)
    json.dumps(checks()[0])
