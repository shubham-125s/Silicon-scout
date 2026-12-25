import pytest

from siliconscout import server
from siliconscout.ontology import BINDINGS, DTS, build

CHIP = """/ {
	soc@0 {
		usb_phy: phy@100 {
			compatible = "qcom,chip-usb-phy";
			status = "disabled";
		};
		idle: phy@200 {
			compatible = "qcom,chip-usb-phy";
		};
		timer@300 { compatible = "acme,timer"; };
	};
	rsc {
		regulators-0 {
			compatible = "qcom,pmic-regulators";
			vdd-l3-supply = <&vreg_s4>;
			vreg_l3: ldo3 {
				regulator-min-microvolt = <880000>;
				regulator-max-microvolt = <912000>;
			};
		};
	};
	vreg_s4: s4 { regulator-name = "s4"; };
};
"""
BOARD = """#include "chip.dtsi"
/ { compatible = "qcom,{name}", "qcom,chip"; };
&usb_phy {
	vdda-phy-supply = <&vreg_l3>;
	status = "okay";
};
&vreg_l3 { regulator-max-microvolt = <920000>; };
"""
RULE = """
properties:
  compatible:
    const: qcom,chip-usb-phy
  vdda-phy-supply:
    description: 0.88V supply
required: [vdda-phy-supply]
"""


@pytest.fixture
def linux(tmp_path):
    (tmp_path / DTS).mkdir(parents=True)
    (tmp_path / BINDINGS).mkdir(parents=True)
    (tmp_path / DTS / "chip.dtsi").write_text(CHIP)
    for name in ("one", "two"):
        (tmp_path / DTS / f"{name}.dts").write_text(BOARD.replace("{name}", name))
    (tmp_path / BINDINGS / "phy.yaml").write_text(RULE)
    return tmp_path


@pytest.fixture
def graph_file(linux, tmp_path, monkeypatch):
    path = tmp_path / "ontology.ttl"
    build(linux)[0].serialize(path)
    monkeypatch.setattr(server, "GRAPH", path)
    server.load.cache_clear()
    yield path
    server.load.cache_clear()
