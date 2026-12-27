"""MCP server: four tools for the agents that only read. Start it with: python -m siliconscout.server

The agent writes the queries, so they are checked first and stopped if they take too long.
"""

import json
import time
from functools import cache
from pathlib import Path
from threading import Lock
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from rdflib import RDF, BNode, Graph, Literal, URIRef, Variable
from rdflib.paths import SequencePath
from rdflib.plugins.sparql import CUSTOM_EVALS, prepareQuery
from rdflib.plugins.sparql.evaluate import evalBGP

from siliconscout.ontology import GOLDEN, SS, files_of_test_cases

GRAPH = Path(__file__).parent.parent / "build" / "ontology.ttl"
SCHEMA = Path(__file__).with_name("schema.ttl").read_text(encoding="utf-8")
MAX_ROWS = 100
TIMEOUT = 30.0  # seconds
EXAMPLE = """SELECT ?other ?supply ?low ?source WHERE {
  ?board ss:name "BOARD" ; ss:usesChip ?chip .
  ?peer ss:usesChip ?chip ; ss:name ?other . FILTER(?peer != ?board)
  ?block ss:onBoard ?peer ; ss:label "LABEL" ; ss:hasSupply ?s .
  ?s ss:name ?supply ; ss:source ?source ; ss:fedBy ?regulator .
  OPTIONAL { ?regulator ss:minimum ?limit . ?limit ss:microvolts ?low }
}"""

mcp = MCPServer("siliconscout")
loading = Lock()  # tools run in threads, and two first calls must not both load the graph


class TimedGraph(Graph):
    """Stops a query that runs past the deadline. shortcut: only checked when facts are read, enough for rdflib."""

    deadline = float("inf")

    def triples(self, triple):
        for found in super().triples(triple):
            if time.monotonic() > self.deadline:
                raise ToolError(f"Query stopped after {TIMEOUT} s. Start from a specific name or board, and link every "
                                "pattern to the ones before it.")
            yield found


@cache
def load() -> Graph:
    if not GRAPH.exists():
        raise ToolError(f"No ontology at {GRAPH}. Build it: python -m siliconscout.ontology ../linux {GRAPH}")
    graph = Graph().parse(GRAPH)
    hidden = files_of_test_cases(GOLDEN)
    if any(str(s).rpartition("/")[2].partition(":")[0] in hidden for s in graph.objects(None, SS.source)):
        raise ToolError(f"{GRAPH} contains test case boards. Build it again without --all-boards.")
    return graph


def connected_order(ctx, part):
    """Match the patterns of a query so that each one shares a variable with those before it.

    rdflib starts with every pattern that has a fixed value. With two fixed names it then tries every pair of them.
    """
    if part.name != "BGP":  # a plain list of patterns
        raise NotImplementedError  # tells rdflib to handle this part itself

    def unknown(triple) -> set:
        return {term for term in triple if isinstance(term, Variable | BNode) and ctx[term] is None}

    waiting = [(unknown(triple), triple) for triple in part.triples]
    ordered, known = [], set()
    while waiting:
        costs = [(bool(known and names and not names & known), len(names - known), triple[1] == RDF.type)
                 for names, triple in waiting]
        names, triple = waiting.pop(costs.index(min(costs)))
        ordered.append(triple)
        known |= names
    return evalBGP(ctx, ordered)


CUSTOM_EVALS["connected_order"] = connected_order


def depends_on_a_name(sparql: str) -> bool:
    """Whether a rule compares something with fixed text that is not a general fact.

    General facts are supply names, chip names, `compatible` texts and what the bindings say. Any other fixed text, such
    as a board name, a label, a path or a file, only fits the board that the rule was learned from.
    shortcut: a general fact that is not linked to anything is refused too, and numbers are not checked.
    """
    triples, comparisons, given = [], [], []

    def collect(part) -> None:
        if isinstance(part, dict):  # rdflib's parts of a query are dicts with a name
            kind = getattr(part, "name", "")
            if "triples" in part:
                terms = [term for item in part["triples"] for term in item]
                triples.extend(zip(terms[::3], terms[1::3], terms[2::3], strict=True))
            if kind in ("RelationalExpression", "Builtin_CONTAINS", "Builtin_REGEX", "Builtin_STRSTARTS",
                        "Builtin_STRENDS"):
                comparisons.append(_terms(part))
            if kind in ("Extend", "Bind"):
                given.append((part["var"], _terms(part["expr"])))
            if kind == "InlineData":
                comparisons.append(_terms(part))
            if kind == "values":
                comparisons.extend([*row, *row.values()] for row in part["res"])
            part = part.values()
        elif not isinstance(part, list | tuple):
            return
        for inner in part:
            collect(inner)

    collect(prepareQuery(sparql, initNs={"ss": SS}).algebra)
    steps = [(s, [str(step).removeprefix(str(SS)) for step in (p.args if isinstance(p, SequencePath) else [p])], o)
             for s, p, o in triples]
    general_things = {o for _, path, o in steps if path[-1] in ("hasSupply", "usesChip", "hasRule")}
    general_things |= {s for s, path, _ in steps if path[0] in ("fedBy", "required", "namePattern", "description")}
    general_things |= {s for s, path, o in steps
                       if path == [str(RDF.type)] and o in (SS.Supply, SS.Chip, SS.SupplyRule)}
    general = set()
    for s, path, o in steps:
        if path[-1] in ("compatible", "description", "namePattern") or path[-1] == "name" and (
                path[-2] in ("hasSupply", "usesChip", "hasRule") if len(path) > 1 else s in general_things):
            general.add(o)
        elif _is_text(o):
            return True
        if any(isinstance(term, URIRef) and term not in SS for term in (s, o)):
            return True  # the address of one board or part
    for variable, terms in given:
        names = {term for term in terms if isinstance(term, Variable)}
        if names and names <= general:
            general.add(variable)
        elif not names:
            comparisons.append([variable, *terms])
    return any(any(map(_is_text, terms)) and not {t for t in terms if isinstance(t, Variable)} <= general
               for terms in comparisons)


def _terms(part) -> list:
    """All variables and fixed values inside a part of a query."""
    if isinstance(part, dict):
        part = list(part.values())
    return [term for inner in part for term in _terms(inner)] if isinstance(part, list | tuple | set) else [part]


def _is_text(term) -> bool:
    return isinstance(term, Literal) and isinstance(term.toPython(), str)


def select(sparql: str, must_return: str = "", graph: Graph | None = None):
    """Check the query, then return its rows one by one."""
    if graph is None:
        with loading:
            graph = load()
    try:
        query = prepareQuery(sparql, initNs=dict(graph.namespaces()))
    except Exception as error:  # rdflib raises many kinds
        raise ToolError(f"Query refused, it cannot be read: {error}") from error
    # FROM can open local files (such as the golden answers) and SERVICE calls other computers.
    if query.algebra.name != "SelectQuery" or query.algebra.datasetClause or "ServiceGraphPattern" in repr(query.algebra):
        raise ToolError("Query refused: only SELECT is allowed, without FROM or SERVICE.")
    if must_return and must_return not in map(str, query.algebra.PV):
        raise ToolError(f"The query must return ?{must_return}.")
    timed = TimedGraph(graph.store, graph.identifier)
    timed.deadline = time.monotonic() + TIMEOUT
    for row in timed.query(query):
        yield {name: value.toPython() for name, value in row.asdict().items()}


@mcp.tool(description=f"""Ask the hardware graph a question in SPARQL (SELECT only, the ss: prefix is set).
Returns at most {MAX_ROWS} rows; "more" is true if there were more. Voltages are in microvolts.

Example: how do other boards with the same chip wire this block?
{EXAMPLE}

Vocabulary:
{SCHEMA}""")
def query_ontology(sparql: str) -> dict[str, Any]:
    rows = []
    for row in select(sparql):
        if len(rows) == MAX_ROWS:
            return {"rows": rows, "more": True}
        rows.append(row)
    return {"rows": rows, "more": False}


@mcp.tool()
def past_fixes() -> list[dict]:
    """Mistakes that maintainers already fixed, with the lines before and after and the reason. Learn rules from these."""
    cases = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines()]
    return [case for case in cases if case["role"] == "teach"]


@mcp.tool()
def run_rule(sparql: str) -> dict[str, Any]:
    """Run a mistake-finding rule on every board. A rule is a SPARQL SELECT that matches the mistake.

    It must return ?source, the file and line of the suspicious setting. Boards share files, so each place is reported
    once. "places" counts them all, "findings" lists the first ones. Findings are candidates, not confirmed bugs.
    """
    findings: dict[str, dict] = {}
    for row in select(sparql, must_return="source"):
        findings.setdefault(row.get("source"), row)
    if depends_on_a_name(sparql):
        raise ToolError("Rule refused: it depends on a name, label, path or file, so it only fits boards that use the same "
                        "one. Describe the cause instead, with supply names, chip names, compatible texts or voltages.")
    return {"places": len(findings), "findings": [findings[source] for source in sorted(findings, key=str)][:MAX_ROWS]}


WIRING = """SELECT ?board ?block ?type ?supply ?source ?label ?low ?flagged WHERE {
  ?s ss:name "NAME" ; ss:source ?flagged .
  ?b ss:hasSupply ?s ; ss:onBoard ?on ; ss:label ?block ; ss:ofType ?t ; ss:hasSupply ?o .
  ?on ss:name ?board . ?t ss:compatible ?type .
  ?o ss:name ?supply ; ss:source ?source ; ss:fedBy ?r . ?r ss:label ?label ; ss:minimum ?m . ?m ss:microvolts ?low }"""


@mcp.tool()
def similar_wiring(source: str) -> dict[str, Any]:
    """Compare one power supply setting with how the same supplies are wired elsewhere.

    source is the file and line of the setting. The answer has the block it belongs to with the lowest voltage each supply
    can get, other blocks with the same supplies on the same board, on other boards, and a count of which supply is lower.
    """
    names = [row["name"] for row in select(f"SELECT DISTINCT ?name WHERE {{ ?s ss:source {json.dumps(source)} ; "
                                           "ss:name ?name ; a ss:Supply }")]
    if not names:
        raise ToolError(f"No power supply setting at {source}. Use the ?source text of a finding.")
    name = names[0]
    blocks: dict[tuple, dict] = {}
    for row in select(WIRING.replace("NAME", name)):
        block = blocks.setdefault((row["board"], row["flagged"]), {
            "board": row["board"], "block": row["block"], "type": row["type"]})
        block[row["supply"]] = {"volts": row["low"] / 1e6, "regulator": row["label"], "source": row["source"]}
    place = next((block for (_, flagged), block in blocks.items() if flagged == source), None)
    if place is None or name not in place:
        raise ToolError(f"The voltage at {source} is not known.")
    pairs = [key for key, value in place.items() if isinstance(value, dict) and key != name]
    others = {flagged: block for (_, flagged), block in blocks.items()  # boards share files, so count each place once
              if flagged != source and name in block and any(pair in block for pair in pairs)}
    count: dict[str, int] = {}
    for pair in pairs:
        both = [(b[name]["volts"], b[pair]["volts"]) for b in others.values() if pair in b]
        count |= {f"{name} lower than {pair}": sum(a < b for a, b in both),
                  f"{name} higher than {pair}": sum(a > b for a, b in both), "equal": sum(a == b for a, b in both)}
    here = [block for block in others.values() if block["board"] == place["board"]]
    elsewhere = [block for block in others.values() if block["board"] != place["board"]]
    elsewhere.sort(key=lambda block: (block["type"] != place["type"], block["board"]))
    return {"place": place, "same_board": here[:8], "other_boards": elsewhere[:8], "how_others_do_it": count,
            "note": "Voltages are the lowest that the regulator may give. Many boards copy each other."}


if __name__ == "__main__":
    mcp.run()
