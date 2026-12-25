import json

from rdflib import OWL, RDF

from siliconscout.ontology import BINDINGS, DTS, SS, build, files_of_test_cases


def ask(graph, query):
    return sorted(tuple(value.toPython() for value in row) for row in graph.query(query))


def test_a_supply_can_be_followed_to_its_voltage_and_source_lines(linux):
    graph, _ = build(linux)
    rows = ask(graph, """
        SELECT ?chip ?path ?supplySource ?low ?lowSource ?high ?highSource WHERE {
            ?block ss:onBoard ?board ; ss:path ?path ; ss:enabled true ; ss:hasSupply ?supply .
            ?board ss:name "one" ; ss:usesChip/ss:name ?chip .
            ?supply ss:name "vdda-phy" ; ss:source ?supplySource ; ss:fedBy ?regulator .
            ?regulator ss:label "vreg_l3" ; ss:minimum ?min ; ss:maximum ?max .
            ?min ss:microvolts ?low ; ss:source ?lowSource .
            ?max ss:microvolts ?high ; ss:source ?highSource .
        }""")
    assert rows == [("qcom,chip", "/soc@0/phy@100", f"{DTS}/one.dts:4",
                     880000, f"{DTS}/chip.dtsi:17", 920000, f"{DTS}/one.dts:7")]


def test_a_missing_required_supply_can_be_found(linux):
    graph, _ = build(linux)
    rows = ask(graph, """
        SELECT ?board ?path ?name ?volts ?file WHERE {
            ?block a ss:Block ; ss:enabled true ; ss:onBoard/ss:name ?board ; ss:path ?path ; ss:ofType/ss:hasRule ?rule .
            ?rule ss:required true ; ss:name ?name ; ss:microvolts ?volts ; ss:source ?file .
            FILTER NOT EXISTS { ?block ss:hasSupply/ss:name ?name }
        }""")
    assert rows == [(b, "/soc@0/phy@200", "vdda-phy", 880000, f"{BINDINGS}/phy.yaml") for b in ("one", "two")]


def test_a_regulator_knows_the_power_chip_it_sits_in(linux):
    graph, _ = build(linux)
    rows = ask(graph, """
        SELECT ?compatible WHERE {
            ?r ss:label "vreg_l3" ; ss:onBoard/ss:name "one" ; ss:partOf/ss:ofType/ss:compatible ?compatible }""")
    assert rows == [("qcom,pmic-regulators",)]


def test_every_regulator_has_a_name(linux):
    graph, _ = build(linux)
    rows = ask(graph, 'SELECT ?label ?name WHERE { ?r a ss:Regulator ; ss:onBoard/ss:name "one" ; ss:label ?label ; ss:name ?name }')
    assert rows == [("vreg_l3", "vreg_l3"), ("vreg_s4", "s4")]  # ldo3 has no regulator-name, so its label is used


def test_nodes_without_power_information_are_left_out(linux):
    graph, _ = build(linux)
    assert not any("timer" in str(s) for s in graph.subjects())


def test_boards_that_use_a_hidden_file_are_left_out(linux):
    (linux / DTS / "three.dts").write_text('#include "two.dts"\n')
    graph, report = build(linux, hidden={"two.dts"})
    assert ask(graph, "SELECT ?n WHERE { ?b a ss:Board ; ss:name ?n }") == [("one",)]
    assert report["boards hidden"] == 2
    assert not any("two.dts" in str(o) for o in graph.objects())


def test_only_test_cases_are_hidden(tmp_path):
    cases = [{"role": "teach", "file": "a.dts"}, {"role": "test", "file": "b.dts"}]
    (tmp_path / "cases.jsonl").write_text("\n".join(map(json.dumps, cases)))
    assert files_of_test_cases(tmp_path / "cases.jsonl") == {"b.dts"}


def test_every_fact_has_a_source_and_uses_declared_words_only(linux):
    graph, _ = build(linux)
    declared = {s for kind in (OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty)
                for s in graph.subjects(RDF.type, kind)}
    data = {s for s, kind in graph.subject_objects(RDF.type) if kind in SS}
    assert data
    for thing in data:
        assert (thing, SS.source, None) in graph, thing
        assert {p for p in graph.predicates(thing) if p != RDF.type} <= declared
        assert set(graph.objects(thing, RDF.type)) <= declared
