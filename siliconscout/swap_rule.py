"""First rule, learned from golden case01.

A Qualcomm USB QMP PHY needs about 0.88 V on vdda-phy and 1.2 V on vdda-pll.
If vdda-phy is the higher of the two, the supplies are swapped.

Run it on a folder of board files: python -m siliconscout.swap_rule <folder>
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
INCLUDE = re.compile(r'#include\s+"([^"]+)"')
REGULATOR = re.compile(
    r"(&\w+|(?:\w+:\s*)+[\w@-]+)\s*\{[^{}]*?regulator-min-microvolt\s*=\s*<(\d+)>"
)
PHY_NODE = re.compile(r"(&?[\w:@ ,.-]+?)\s*\{([^{}]*?vdda-phy-supply[^{}]*)")
NAME_VOLTAGE = re.compile(r"_(\d)p(\d+)$")


@dataclass(frozen=True)
class Finding:
    file: str
    node: str
    phy_supply: str
    phy_uv: int
    pll_supply: str
    pll_uv: int


def load(folder: Path) -> dict[str, str]:
    """Read every .dts/.dtsi file, without comments."""
    paths = sorted(p for p in folder.rglob("*") if p.suffix in {".dts", ".dtsi", ".dtso"})
    return {p.name: COMMENT.sub("", p.read_text(encoding="utf-8", errors="replace")) for p in paths}


def included(files: dict[str, str], name: str, seen: set[str] | None = None) -> set[str]:
    """Return the file and everything it includes."""
    seen = set() if seen is None else seen
    if name in files and name not in seen:
        seen.add(name)
        for path in INCLUDE.findall(files[name]):
            included(files, Path(path).name, seen)
    return seen


def voltages(text: str) -> dict[str, int]:
    """Map each regulator label in a file to its minimum voltage in microvolts."""
    found: dict[str, int] = {}
    for header, microvolts in REGULATOR.findall(text):
        labels = [header[1:]] if header.startswith("&") else re.findall(r"(\w+):", header)
        found.update(dict.fromkeys(labels, int(microvolts)))
    return found


def supply(body: str, name: str) -> str | None:
    match = re.search(rf"{name}-supply\s*=\s*<&(\w+)>", body)
    return match[1] if match else None


def voltage(label: str, known: dict[str, int]) -> int | None:
    """Use the declared voltage, or the one in the name (vreg_l3e_1p2 is 1.2 V)."""
    if label in known:
        return known[label]
    match = NAME_VOLTAGE.search(label)
    return round(float(f"{match[1]}.{match[2]}") * 1_000_000) if match else None


def find_swapped(files: dict[str, str]) -> list[Finding]:
    per_file = {name: voltages(text) for name, text in files.items()}
    findings = []
    for name, text in files.items():
        known: dict[str, int] = {}
        for other in sorted(included(files, name)):
            known.update(per_file[other])
        for node, body in PHY_NODE.findall(text):
            if "usb" not in node:  # the rule is only confirmed for USB PHYs
                continue
            phy, pll = supply(body, "vdda-phy"), supply(body, "vdda-pll")
            if phy is None or pll is None:
                continue
            phy_uv, pll_uv = voltage(phy, known), voltage(pll, known)
            if phy_uv is not None and pll_uv is not None and phy_uv > pll_uv:
                findings.append(Finding(name, node.strip(), phy, phy_uv, pll, pll_uv))
    return findings


def main() -> None:
    findings = find_swapped(load(Path(sys.argv[1])))
    for f in findings:
        print(f"{f.file} {f.node}: vdda-phy={f.phy_uv / 1e6:.2f}V ({f.phy_supply}), "
              f"vdda-pll={f.pll_uv / 1e6:.2f}V ({f.pll_supply})")
    print(f"{len(findings)} suspicious nodes in {len({f.file for f in findings})} files")


if __name__ == "__main__":
    main()
