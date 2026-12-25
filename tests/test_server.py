import asyncio
import json

import pytest
from mcp import Client

from siliconscout import server
from siliconscout.ontology import DTS

SUPPLIES = "SELECT ?source WHERE { ?s a ss:Supply ; ss:source ?source }"


def call(tool, **arguments):
    """Call a tool the way an agent does. Returns (failed, result or error text)."""
    async def run():
        async with Client(server.mcp) as client:
            return await client.call_tool(tool, arguments)
    result = asyncio.run(run())
    return result.is_error, result.content[0].text if result.is_error else result.structured_content


def test_the_agent_sees_three_tools_and_the_vocabulary():
    async def run():
        async with Client(server.mcp) as client:
            return (await client.list_tools()).tools
    tools = {tool.name: tool.description for tool in asyncio.run(run())}
    assert set(tools) == {"query_ontology", "past_fixes", "run_rule"}
    assert "ss:fedBy" in tools["query_ontology"]


def test_the_example_query_compares_boards(graph_file):
    query = server.EXAMPLE.replace("BOARD", "one").replace("LABEL", "usb_phy")
    failed, result = call("query_ontology", sparql=query)
    assert not failed
    assert result["rows"] == [{"other": "two", "supply": "vdda-phy", "low": 880000, "source": f"{DTS}/two.dts:4"}]


def test_long_answers_are_cut_and_say_so(graph_file, monkeypatch):
    monkeypatch.setattr(server, "MAX_ROWS", 1)
    _, result = call("query_ontology", sparql=SUPPLIES)
    assert (len(result["rows"]), result["more"]) == (1, True)


@pytest.mark.parametrize("tool", ["query_ontology", "run_rule"])
@pytest.mark.parametrize("sparql", [
    "SELECT nonsense",
    "ASK { ?s ?p ?o }",
    "SELECT * FROM <file:golden/cases.jsonl> { ?s ?p ?source }",
    "SELECT * { SERVICE <http://localhost:9/> { ?s ?p ?source } }",
    "SELECT * { SERV\\u0049CE <http://localhost:9/> { ?s ?p ?source } }",
    "SELECT ?source { ?s ss:source ?source FILTER NOT EXISTS { SERVICE <http://localhost:9/> { ?s ?p ?o } } }",
])
def test_bad_or_outside_queries_are_refused(graph_file, tool, sparql):
    failed, message = call(tool, sparql=sparql)
    assert failed and "Query refused" in message


def test_a_slow_query_is_stopped(graph_file, monkeypatch):
    monkeypatch.setattr(server, "TIMEOUT", 0.2)
    failed, message = call("query_ontology", sparql="SELECT * { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i FILTER(?a = 1) }")
    assert failed and "stopped after 0.2 s" in message


def test_a_rule_reports_each_place_once(graph_file):
    failed, result = call("run_rule", sparql=SUPPLIES)
    assert not failed
    assert result["places"] == 3  # chip.dtsi is shared by both boards, and each board adds one line
    assert {row["source"] for row in result["findings"]} == {
        f"{DTS}/chip.dtsi:15", f"{DTS}/one.dts:4", f"{DTS}/two.dts:4"}


@pytest.mark.parametrize("kind", ["Supply", "NoSuchThing"])
def test_a_rule_must_say_where_even_if_it_finds_nothing(graph_file, kind):
    failed, message = call("run_rule", sparql=f"SELECT ?s WHERE {{ ?s a ss:{kind} }}")
    assert failed and "?source" in message


def test_past_fixes_never_show_a_test_case():
    failed, result = call("past_fixes")
    assert not failed
    assert [case["id"] for case in result["result"]] == ["case01", "case07", "case10", "case12", "case17"]
    assert all(case["maintainer_reason"] for case in result["result"])


def test_a_missing_graph_says_how_to_build_it(graph_file):
    graph_file.unlink()
    failed, message = call("query_ontology", sparql=SUPPLIES)
    assert failed and "python -m siliconscout.ontology" in message


def test_a_graph_that_contains_test_boards_is_refused(graph_file, tmp_path, monkeypatch):
    cases = tmp_path / "cases.jsonl"
    cases.write_text(json.dumps({"role": "test", "file": "two.dts"}))
    monkeypatch.setattr(server, "GOLDEN", cases)
    failed, message = call("query_ontology", sparql=SUPPLIES)
    assert failed and "test case" in message


def test_a_query_that_names_two_supplies_does_not_try_every_pair(graph_file, monkeypatch):
    """The shape Scout wrote on its first real run. In written order it is quick, in rdflib's order it is not."""
    facts = "".join(f'<urn:b{n}> ss:hasSupply <urn:a{n}>, <urn:l{n}> . <urn:a{n}> ss:name "phy" . <urn:l{n}> ss:name "pll" .\n'
                    for n in range(1500))
    graph_file.write_text(f"@prefix ss: <{server.SS}> .\n{facts}")
    monkeypatch.setattr(server, "TIMEOUT", 3)
    failed, result = call("query_ontology", sparql="""SELECT (COUNT(*) AS ?n) WHERE {
        ?block ss:hasSupply ?a, ?b . ?a ss:name "phy" . ?b ss:name "pll" }""")
    assert not failed, result
    assert result["rows"] == [{"n": 1500}]
