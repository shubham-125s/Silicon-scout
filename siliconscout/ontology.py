"""Build the ontology: a graph of boards, chips, blocks, supplies, regulators and voltages, with a source for each fact.

python -m siliconscout.ontology ../linux build/ontology.ttl

Boards that use a file from a golden `test` case are left out, because current Linux already contains the fixes.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import quote

from rdflib import RDF, Graph, Literal, Namespace, URIRef

from siliconscout.bindings import Bindings
from siliconscout.dts import Board, Node, read_board

SS = Namespace("http://siliconscout.local/ontology#")
DATA = "http://siliconscout.local/data/"
DTS = "arch/arm64/boot/dts/qcom"
BINDINGS = "Documentation/devicetree/bindings"
GOLDEN = Path(__file__).parent.parent / "golden" / "cases.jsonl"
LIMITS = {"regulator-min-microvolt": SS.minimum, "regulator-max-microvolt": SS.maximum}


def files_of_test_cases(cases: Path) -> set[str]:
    rows = [json.loads(line) for line in cases.read_text(encoding="utf-8").splitlines()]
    return {row["file"] for row in rows if row["role"] == "test"}


def build(linux: Path, hidden: set[str] = frozenset()) -> tuple[Graph, Counter]:
    """Return the graph, and a count of what was read, hidden or not understood."""
    graph = Graph()
    graph.bind("ss", SS)
    graph.parse(Path(__file__).with_name("schema.ttl"))
    bindings = Bindings(linux / BINDINGS)
    report: Counter = Counter()
    for path in sorted((linux / DTS).glob("*.dts")):
        board = read_board(path)
        if board.files & hidden:
            report["boards hidden"] += 1
            continue
        report["boards read"] += 1
        report.update(board.problems)
        _add_board(graph, path.stem, board, bindings, report)
    return graph, report


def _add_board(graph: Graph, name: str, board: Board, bindings: Bindings, report: Counter) -> None:
    board_iri = _iri("board", name)
    compatible = board.root.props["compatible"]
    chip = _strings(compatible.value)[-1]  # the list goes from the exact board to the chip
    _add(graph, board_iri, SS.Board, compatible.source, name=name, usesChip=_iri("chip", chip))
    _add(graph, _iri("chip", chip), SS.Chip, compatible.source, name=chip)

    supplies = {node: _supplies(node, board) for node in board.root.walk()}
    feeding = {regulator for wired in supplies.values() for regulator in wired.values()}
    rules = {node: bindings.rules(_compatibles(node)) for node in supplies}
    blocks = {node for node in supplies if supplies[node] or rules[node]}

    for node, wired in supplies.items():
        iri = _iri("board", name, node.path)
        is_regulator = node in feeding or any(p.startswith("regulator-") for p in node.props)
        if is_regulator:
            written = _strings(node.props["regulator-name"].value) if "regulator-name" in node.props else []
            _add(graph, iri, SS.Regulator, node.source, name=[*written, *node.labels, node.name][0])
            if node.parent in blocks:
                graph.add((iri, SS.partOf, _iri("board", name, node.parent.path)))
            for prop, limit in LIMITS.items():
                if prop in node.props:
                    voltage = URIRef(f"{iri}#{prop}")
                    graph.add((iri, limit, voltage))
                    microvolts = int(node.props[prop].value.strip("<>"), 0)
                    _add(graph, voltage, SS.Voltage, node.props[prop].source, microvolts=microvolts)
        if node in blocks:
            _add(graph, iri, SS.Block, node.source)
            if "compatible" in node.props:
                graph.add((iri, SS.ofType, _add_type(graph, node, rules[node])))
        if is_regulator or node in blocks:
            _set(graph, iri, onBoard=board_iri, path=node.path, enabled=node.enabled)
            for label in node.labels:
                _set(graph, iri, label=label)
        for supply, regulator in wired.items():
            supply_iri = URIRef(f"{iri}#{supply}")
            graph.add((iri, SS.hasSupply, supply_iri))
            _add(graph, supply_iri, SS.Supply, node.props[supply].source, name=supply.removesuffix("-supply"))
            if regulator is None:
                report[f"{node.props[supply].source}: {supply} has no known regulator"] += 1
            else:
                _set(graph, supply_iri, fedBy=_iri("board", name, regulator.path))


def _add_type(graph: Graph, node: Node, rules: dict) -> URIRef:
    """A block type and its supply rules. Boards share these, so they are only added once."""
    compatibles = _compatibles(node)
    type_iri = _iri("type", " ".join(compatibles))
    _set(graph, type_iri, source=f"{DTS}/{node.props['compatible'].source}")
    if (type_iri, RDF.type, SS.BlockType) in graph:
        return type_iri
    graph.add((type_iri, RDF.type, SS.BlockType))
    for compatible in compatibles:
        _set(graph, type_iri, compatible=compatible)
    for name, rule in rules.items():
        rule_iri = URIRef(f"{type_iri}#{quote(name)}")
        graph.add((type_iri, SS.hasRule, rule_iri))
        graph.add((rule_iri, RDF.type, SS.SupplyRule))
        _set(graph, rule_iri, required=rule.required, **{"namePattern" if rule.is_pattern else "name": name})
        for file in rule.sources:
            _set(graph, rule_iri, source=f"{BINDINGS}/{file}")
        for microvolts in rule.microvolts:
            _set(graph, rule_iri, microvolts=microvolts)
        if rule.description:
            _set(graph, rule_iri, description=rule.description)
    return type_iri


def _supplies(node: Node, board: Board) -> dict[str, Node | None]:
    """Each `x-supply = <&label>` of a node, with the regulator it points to."""
    found = {}
    for name, prop in node.props.items():
        if name.endswith("-supply"):
            label = re.fullmatch(r"<\s*&(\w+)\s*>", prop.value)
            found[name] = board.labels.get(label[1]) if label else None
    return found


def _compatibles(node: Node) -> tuple[str, ...]:
    return tuple(_strings(node.props["compatible"].value)) if "compatible" in node.props else ()


def _strings(value: str) -> list[str]:
    return re.findall(r'"([^"]*)"', value)


def _iri(*parts: str) -> URIRef:
    return URIRef(DATA + quote("/".join(part.strip("/") for part in parts), safe="/@,"))


def _add(graph: Graph, subject: URIRef, kind: URIRef, source: str, **values) -> None:
    graph.add((subject, RDF.type, kind))
    _set(graph, subject, source=f"{DTS}/{source}", **values)


def _set(graph: Graph, subject: URIRef, **values) -> None:
    for name, value in values.items():
        graph.add((subject, SS[name], value if isinstance(value, URIRef) else Literal(value)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the ontology from a Linux checkout (which is only read).")
    parser.add_argument("linux", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--all-boards", action="store_true",
                        help="include golden test boards; never use that graph for scoring")
    args = parser.parse_args()
    graph, report = build(args.linux, set() if args.all_boards else files_of_test_cases(GOLDEN))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    graph.serialize(args.output, format="turtle")
    for kind in ("Board", "Chip", "Block", "Regulator", "Supply", "Voltage", "BlockType", "SupplyRule"):
        report[f"{kind} things"] = len(set(graph.subjects(RDF.type, SS[kind])))
    for line, count in report.items():
        print(f"{count:7} {line}")
    print(f"{len(graph):7} facts written to {args.output}")


if __name__ == "__main__":
    main()
