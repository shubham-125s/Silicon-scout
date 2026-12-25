import textwrap

import pytest

from siliconscout.bindings import Bindings

PHY = """
    properties:
      compatible:
        oneOf:
          - items:
              - enum: ["qcom,new-phy"]
              - const: qcom,old-phy
          - enum: ["qcom,old-phy", "qcom,big-phy"]
      vdda-phy-supply:
        description: Phandle to a 0.88V regulator supply.
      vdda-pll-supply: true
      refgen-supply: true
    required: [compatible, vdda-phy-supply]
    allOf:
      - $ref: /schemas/phy/common.yaml#
      - if:
          properties:
            compatible:
              contains:
                enum: ["qcom,big-phy"]
        then:
          required: [refgen-supply]
        else:
          properties:
            refgen-supply: false
"""
COMMON = """
    properties:
      vin-supply:
        description: Input, 1.8 V or 3300mV.
    patternProperties:
      "^vdd-l[1-3]-supply$": true
"""


@pytest.fixture
def bindings(tmp_path):
    (tmp_path / "phy").mkdir()
    (tmp_path / "phy" / "phy.yaml").write_text(textwrap.dedent(PHY))
    (tmp_path / "phy" / "common.yaml").write_text(textwrap.dedent(COMMON))
    return Bindings(tmp_path)


def test_required_and_optional_supplies(bindings):
    rules = bindings.rules(("qcom,old-phy",))
    assert {name for name, r in rules.items() if r.required} == {"vdda-phy"}
    assert {"vdda-pll", "vin"} <= set(rules)


def test_a_condition_on_the_chip_changes_the_rules(bindings):
    assert "refgen" not in bindings.rules(("qcom,old-phy",))
    assert bindings.rules(("qcom,big-phy",))["refgen"].required


def test_a_newer_chip_uses_the_file_that_lists_it(bindings):
    assert "vdda-phy" in bindings.rules(("qcom,new-phy", "qcom,old-phy"))


def test_each_rule_names_the_file_it_came_from(bindings):
    rules = bindings.rules(("qcom,old-phy",))
    assert rules["vdda-phy"].sources == {"phy/phy.yaml"}
    assert rules["vin"].sources == {"phy/common.yaml"}


def test_voltages_come_only_from_the_description(bindings):
    rules = bindings.rules(("qcom,old-phy",))
    assert rules["vdda-phy"].microvolts == [880_000]
    assert rules["vin"].microvolts == [1_800_000, 3_300_000]
    assert rules["vdda-pll"].microvolts == []


def test_a_group_of_supplies_written_as_a_pattern(bindings):
    rule = bindings.rules(("qcom,old-phy",))["^vdd-l[1-3]$"]
    assert rule.is_pattern and not rule.required


def test_an_undocumented_block_has_no_rules(bindings):
    assert bindings.rules(("acme,thing",)) == {}


@pytest.mark.parametrize("condition, expected", [
    ({"properties": {"compatible": {"contains": {"const": "a"}}}}, True),
    ({"properties": {"compatible": {"enum": ["a"]}}}, False),  # without "contains", every entry must match
    ({"not": {"properties": {"compatible": {"contains": {"const": "a"}}}}}, False),
    ({"anyOf": [{"properties": {"compatible": {"contains": {"const": x}}}} for x in "az"]}, True),
    ({"properties": {"reg": {"minItems": 2}}}, None),  # not about the chip, so we cannot tell
])
def test_conditions(condition, expected):
    from siliconscout.bindings import holds
    assert holds(condition, ("a", "b")) is expected
