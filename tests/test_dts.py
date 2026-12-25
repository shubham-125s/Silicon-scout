from siliconscout.dts import read_board

CHIP = """/ {
	compatible = "qcom,chip";
	soc@0 {
		phy: usb-phy@100 {
			compatible = "qcom,chip-phy";
			status = "disabled";
		};
		extra: extra@200 { };
	};
};
"""


def board(tmp_path, text, **others):
    (tmp_path / "chip.dtsi").write_text(CHIP)
    for name, content in others.items():
        (tmp_path / f"{name}.dtsi").write_text(content)
    (tmp_path / "board.dts").write_text(text)
    return read_board(tmp_path / "board.dts")


def test_board_file_overrides_the_chip_file_and_each_value_keeps_its_own_line(tmp_path):
    b = board(tmp_path, '#include "chip.dtsi"\n\n&phy {\n\tstatus = "okay";\n};\n')
    phy = b.labels["phy"]
    assert phy.path == "/soc@0/usb-phy@100"
    assert (phy.props["status"].value, phy.props["status"].source) == ('"okay"', "board.dts:4")
    assert phy.props["compatible"].source == "chip.dtsi:5"
    assert b.files == {"board.dts", "chip.dtsi"}


def test_comments_are_ignored_but_still_count_as_lines(tmp_path):
    b = board(tmp_path, '/ {\n/* a = <1>;\n */ // b = <1>;\n\turl = "http://x; {y}"; // c\n};\n')
    assert {n: (p.value, p.source) for n, p in b.root.props.items()} == {"url": ('"http://x; {y}"', "board.dts:4")}


def test_properties_that_start_with_a_hash_are_not_preprocessor_lines(tmp_path):
    b = board(tmp_path, "/ {\n\t#size-cells = <0>;\n\tflag;\n};\n")
    assert b.root.props["#size-cells"].value == "<0>"
    assert b.root.props["flag"].value == ""


def test_a_node_can_have_two_labels_and_be_opened_twice(tmp_path):
    b = board(tmp_path, "/ {\n\ta: b: reg { x = <1>; };\n};\n/ {\n\treg { y = <2>; };\n};\n")
    assert b.labels["a"] is b.labels["b"]
    assert set(b.labels["a"].props) == {"x", "y"}


def test_deleted_nodes_and_properties_are_gone(tmp_path):
    b = board(tmp_path, '#include "chip.dtsi"\n/delete-node/ &extra;\n'
                        "&phy {\n\t/delete-property/ status;\n};\n/ {\n\tsoc@0 {\n\t\t/delete-node/ nothing;\n\t};\n};\n")
    assert "extra" not in b.labels
    assert [n.path for n in b.root.walk()] == ["/", "/soc@0", "/soc@0/usb-phy@100"]
    assert "status" not in b.labels["phy"].props


def test_conditional_blocks_and_defined_addresses(tmp_path):
    pmic = "#ifndef SID\n\t#define SID 0\n#endif\n/ {\n\tpmic@SID { };\n};\n"
    b = board(tmp_path, '#define SID 5\n#include "pmic.dtsi"\n#if 0\n/ { off { }; };\n#else\n/ { on { }; };\n#endif\n',
              pmic=pmic)
    assert set(b.root.children) == {"pmic@5", "on"}
    (tmp_path / "pmic_alone.dts").write_text('#include "pmic.dtsi"')
    assert set(read_board(tmp_path / "pmic_alone.dts").root.children) == {"pmic@0"}


def test_missing_files_and_unknown_labels_are_reported(tmp_path):
    b = board(tmp_path, '#include <dt-bindings/x.h>\n#include "gone.dtsi"\n&nobody {\n\tx = <1>;\n};\n')
    assert b.problems == ["board.dts:2: missing include gone.dtsi", "board.dts:3: unknown label &nobody"]


def test_a_disabled_parent_disables_its_children(tmp_path):
    b = board(tmp_path, '/ {\n\ta { status = "disabled"; b { }; };\n\tc { status = "okay"; };\n};\n')
    assert [n.enabled for n in b.root.walk()] == [True, False, False, True]


def test_a_node_can_be_opened_by_its_path(tmp_path):
    b = board(tmp_path, '#include "chip.dtsi"\n&{/} { x = <1>; };\n&{/soc@0/extra@200} { y = <2>; };\n')
    assert "x" in b.root.props
    assert "y" in b.labels["extra"].props
    assert not b.problems


def test_deleting_one_of_two_nodes_with_the_same_label_leaves_the_other(tmp_path):
    b = board(tmp_path, "/ {\n\tone { key: k { }; };\n\ttwo: two { key: k { }; };\n};\n/delete-node/ &two;\n")
    assert b.labels["key"].path == "/one/k"
