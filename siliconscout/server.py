"""MCP server: three tools for the agent. Start it with: python -m siliconscout.server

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
from rdflib import RDF, BNode, Graph, Variable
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
    return {"places": len(findings), "findings": [findings[source] for source in sorted(findings, key=str)][:MAX_ROWS]}


if __name__ == "__main__":
    mcp.run()
