"""Two LangGraph agents that use the MCP tools.

Scout reads one past fix, writes a rule for that mistake and runs it on every board.
Investigator checks the findings one by one and gives a verdict with evidence.

    python -m siliconscout.agents case01 --limit 3

It needs GEMINI_API_KEY in .env. GEMINI_MODEL is optional. If it stops, the same command continues the run.
"""

import argparse
import asyncio
import json
import operator
import os
import sys
import time
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.tools import StructuredTool, ToolException
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from mcp import Client, StdioServerParameters
from pydantic import BaseModel, ValidationError

from siliconscout.ontology import BINDINGS, DTS

ROOT = Path(__file__).parent.parent
SERVER = StdioServerParameters(command=sys.executable, args=["-m", "siliconscout.server"], cwd=ROOT)
MAX_STEPS = 10  # model calls per agent run; the free tier allows few calls a day

# These prompts must not hint at any particular mistake: the agent has to learn it from the case.
SCOUT = """You find hardware description mistakes in Linux device tree files for Qualcomm boards.
You get one mistake that a maintainer already fixed. Write a rule, a SPARQL SELECT that returns ?source, which finds
the same kind of mistake on other boards. The fixed board itself is already correct, so the rule will not match it.
Use query_ontology to learn how the graph describes the parts in the fix. Test a first rule with run_rule by your fourth
reply, even if it is rough, and improve it with the replies you have left: it should match the cause of the mistake,
not one board's names, and it should not match correct boards.
The last rule that runs is your answer. When you are satisfied, reply with one sentence that explains the rule."""

INVESTIGATOR = """You check one suspicious place in a Linux device tree file for a Qualcomm board.
A rule learned from a past fix matched it, but rules can be wrong. Use query_ontology to look for evidence for and
against, such as how boards with the same chip or the same kind of block do it. Then call Verdict.
In sources, list the ?source values from the tool results that your reason relies on. At least one must be a different
place than the suspicious one, otherwise the verdict is not accepted. Use "unsure" if the evidence is weak or mixed."""


class Verdict(BaseModel):
    """Give your final answer about the suspicious place."""

    verdict: Literal["likely_mistake", "not_a_mistake", "unsure"]
    reason: str
    sources: list[str]


class Hunt(TypedDict):
    case_id: str
    limit: int  # how many findings to investigate
    case: dict
    rule: str
    findings: list[dict]
    verdicts: Annotated[list[dict], operator.add]


async def mcp_tools(client: Client) -> dict[str, StructuredTool]:
    """Offer the MCP tools to LangChain. The langchain-mcp-adapters package does not support MCP 2 yet."""
    def wrap(tool) -> StructuredTool:
        async def call(**arguments) -> str:
            result = await client.call_tool(tool.name, arguments)
            text = "\n".join(part.text for part in result.content)
            if result.is_error:
                raise ToolException(text)
            return text
        return StructuredTool.from_function(coroutine=call, name=tool.name, description=tool.description,
                                            args_schema=tool.input_schema, handle_tool_error=True)
    return {tool.name: wrap(tool) for tool in (await client.list_tools()).tools}


def replies(state: MessagesState) -> int:
    return sum(isinstance(message, AIMessage) for message in state["messages"])


def build_agent(model, tools: list, answer: type[BaseModel] | None = None):
    """The usual agent loop: the model asks for tools, reads the results, and repeats until it answers."""
    bound = model.bind_tools([*tools, answer] if answer else tools)

    async def think(state: MessagesState) -> dict:
        start = time.monotonic()
        system, *rest = state["messages"]
        left = f"You have {MAX_STEPS - replies(state)} replies left, including this one."
        reply = await bound.ainvoke([SystemMessage(f"{system.text}\n\n{left}"), *rest])
        did = [(call["name"], call["args"]) for call in reply.tool_calls] or reply.text
        print(f"[model took {time.monotonic() - start:.0f} s] {did}", file=sys.stderr, flush=True)
        return {"messages": [reply]}

    def next_step(state: MessagesState) -> str:
        calls = state["messages"][-1].tool_calls
        answered = answer and any(call["name"] == answer.__name__ for call in calls)
        return "tools" if calls and not answered else END

    def after_tools(state: MessagesState) -> str:
        return "think" if replies(state) < MAX_STEPS else END

    graph = StateGraph(MessagesState)
    graph.add_node("think", think)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "think")
    graph.add_conditional_edges("think", next_step, ["tools", END])
    graph.add_conditional_edges("tools", after_tools, ["think", END])
    return graph.compile()


async def build_graph(model, client: Client, saver=None):
    """load_case -> scout -> investigate (once per finding). The saver stores progress after each step."""
    tools = await mcp_tools(client)
    scout_agent = build_agent(model, [tools["query_ontology"], tools["run_rule"]])
    investigator_agent = build_agent(model, [tools["query_ontology"]], answer=Verdict)

    async def load_case(state: Hunt) -> dict:
        cases = (await client.call_tool("past_fixes", {})).structured_content["result"]
        return {"case": next(case for case in cases if case["id"] == state["case_id"])}

    async def scout(state: Hunt) -> dict:
        ask = [SystemMessage(SCOUT), HumanMessage(json.dumps(state["case"]))]
        messages = (await scout_agent.ainvoke({"messages": ask}))["messages"]
        rule, findings = last_rule(messages)
        return {"rule": rule, "findings": findings}

    async def investigate(state: Hunt) -> dict:
        finding = state["findings"][len(state["verdicts"])]
        question = json.dumps({"past_fix": state["case"], "rule": state["rule"], "suspicious_place": finding})
        messages = (await investigator_agent.ainvoke(
            {"messages": [SystemMessage(INVESTIGATOR), HumanMessage(question)]}))["messages"]
        return {"verdicts": [{"finding": finding, **read_verdict(messages, finding).model_dump()}]}

    def next_finding(state: Hunt) -> str:
        return "investigate" if len(state["verdicts"]) < min(state["limit"], len(state["findings"])) else END

    graph = StateGraph(Hunt)
    graph.add_node("load_case", load_case)
    graph.add_node("scout", scout)
    graph.add_node("investigate", investigate)
    graph.add_edge(START, "load_case")
    graph.add_edge("load_case", "scout")
    graph.add_conditional_edges("scout", next_finding, ["investigate", END])
    graph.add_conditional_edges("investigate", next_finding, ["investigate", END])
    return graph.compile(checkpointer=saver)


def last_rule(messages: list) -> tuple[str, list[dict]]:
    """The last rule that found something, with what the tool found, not what the model says it found.

    If no rule found anything, the last one that ran without an error.
    """
    calls = {}
    rule, findings = "", []
    for message in messages:
        if isinstance(message, AIMessage):
            calls = {call["id"]: call["args"] for call in message.tool_calls}
        elif isinstance(message, ToolMessage) and message.name == "run_rule" and message.status != "error":
            found = json.loads(message.content)["findings"]
            if found or not findings:
                rule, findings = calls[message.tool_call_id]["sparql"], found
    return rule, findings


def read_verdict(messages: list, finding: dict) -> Verdict:
    """Accept a verdict only if it cites places that a tool really returned."""
    calls = [call["args"] for message in messages if isinstance(message, AIMessage)
             for call in message.tool_calls if call["name"] == "Verdict"]
    if not calls:
        return Verdict(verdict="unsure", reason="The investigator gave no verdict.", sources=[])
    try:
        verdict = Verdict(**calls[0])
    except ValidationError as error:
        return Verdict(verdict="unsure", reason=f"The verdict had the wrong shape: {error}", sources=[])
    if verdict.verdict == "unsure":
        return verdict
    seen = {finding["source"]}
    for message in messages:
        if isinstance(message, ToolMessage) and message.status != "error":
            seen |= {value for row in json.loads(message.content)["rows"] for value in row.values()
                     if str(value).startswith((DTS, BINDINGS))}
    unseen = [source for source in verdict.sources if source not in seen]
    if unseen or set(verdict.sources) <= {finding["source"]}:
        problem = f"cites places no tool returned: {unseen}" if unseen else "cites nothing beyond the finding itself"
        return Verdict(verdict="unsure", reason=f"Not trusted, it {problem}. It said {verdict.verdict}: {verdict.reason}",
                       sources=[])
    return verdict


def read_env(path: Path) -> None:
    """Load KEY=value lines. Variables that are already set win."""
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        name, equals, value = line.partition("=")
        if equals and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


async def hunt(model, server, case_id: str, limit: int, saved: Path) -> None:
    """Run the agents and print each result as it arrives. An unfinished run of the same case is continued."""
    config = {"configurable": {"thread_id": case_id}}
    async with Client(server) as client, AsyncSqliteSaver.from_conn_string(str(saved)) as saver:
        graph = await build_graph(model, client, saver)
        start = {"case_id": case_id, "limit": limit}
        old = await graph.aget_state(config)
        if old.next:
            start = None  # tells LangGraph to continue from the saved step
            print(f"Continuing the unfinished run, with its old limit. Delete {saved} to start over.", file=sys.stderr)
            print(json.dumps({"so far": {k: v for k, v in old.values.items() if k != "case"}}, indent=2), flush=True)
        try:
            async for update in graph.astream(start, config, durability="sync"):
                for node, result in update.items():
                    if node != "load_case":
                        print(json.dumps({node: result}, indent=2), flush=True)
        except Exception:
            print("Stopped. Progress is saved, run the same command again to continue.", file=sys.stderr)
            raise
        await saver.adelete_thread(case_id)


def gemini(per_minute: int = 5, default: str = "gemini-3.8-flash", **settings):
    """The model and its name. Reads the key from .env."""
    read_env(ROOT / ".env")
    if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
        sys.exit("No GEMINI_API_KEY. Put GEMINI_API_KEY=... in .env (free key: https://aistudio.google.com/apikey)")
    from langchain_google_genai import ChatGoogleGenerativeAI  # slow to import, and the tests do not need it

    name = os.environ.get("GEMINI_MODEL", default)
    return ChatGoogleGenerativeAI(model=name, rate_limiter=InMemoryRateLimiter(requests_per_second=per_minute / 60),
                                  **settings), name


def main() -> None:
    parser = argparse.ArgumentParser(description="Learn a rule from one past fix and look for the mistake elsewhere.")
    parser.add_argument("case", choices=["case01", "case07", "case10", "case12", "case17"], help="a teach case")
    parser.add_argument("--limit", type=int, default=3, help="how many findings to investigate (default 3)")
    args = parser.parse_args()
    model, _ = gemini()
    asyncio.run(hunt(model, SERVER, args.case, args.limit, saved=ROOT / "build" / "runs.sqlite"))


if __name__ == "__main__":
    main()
