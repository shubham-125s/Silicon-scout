"""The guard stands between the agents and their tools. Every call is decided here, in code, before the tool sees it.

allow: the tool runs. block: it does not, and the agent is told why. ask: a person has to approve this exact patch first.
What an agent was told, or what it read in a commit message, makes no difference here.
"""

import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from opentelemetry.trace import Tracer

from siliconscout.ontology import DTS

MAX_CALLS = 12  # tool calls per agent in one run
READ = {"query_ontology", "similar_wiring", "read_binding", "read_lines", "file_history", "show_commit"}
ALLOWED = {
    "Coordinator": {"past_fixes", "similar_wiring", "read_lines"},
    "Scout": {"query_ontology", "run_rule"},
    "Hardware rules": {"read_binding", "read_lines"},
    "Similar boards": {"similar_wiring", "read_lines"},
    "Change history": {"file_history", "show_commit"},
    "Skeptic": READ,
    "Fixer": {"read_lines", "edit_copy"},
    "Tester": {"run_checks"},
    "Publisher": {"save_patch"},
}
PLAIN_NAME = re.compile(r"[\w.,-]+\.(dts|dtsi)")


@dataclass(frozen=True)
class Decision:
    action: str  # allow, block or ask
    reason: str


def fingerprint(patch: str) -> str:
    return hashlib.sha256(patch.encode()).hexdigest()


def secrets() -> list[str]:
    return [value for name, value in os.environ.items()
            if re.search(r"KEY|TOKEN|SECRET|PASSWORD", name) and len(value) >= 12]


class Guard:
    def __init__(self, file: str, tracer: Tracer):
        self.file = file  # the only file that may be changed, and only in the safe copy
        self.tracer = tracer
        self.approved = ""  # fingerprint of the patch that a person approved
        self.calls: Counter = Counter()

    def decide(self, agent: str, tool: str, args: dict) -> Decision:
        text = json.dumps(args, ensure_ascii=False)
        if tool not in ALLOWED.get(agent, set()):
            return Decision("block", f"{agent} is not allowed to use {tool}")
        if any(secret in text for secret in secrets()):
            return Decision("block", "the call contains a key")
        if self.calls[agent] >= MAX_CALLS:
            return Decision("block", f"{agent} already used its {MAX_CALLS} tool calls")
        if "file" in args and not PLAIN_NAME.fullmatch(str(args["file"])):
            return Decision("block", "a file must be the plain name of a .dts or .dtsi file")
        if tool == "edit_copy" and args.get("file") != self.file:
            return Decision("block", f"only {self.file} may be changed in this run")
        if tool == "save_patch" and fingerprint(str(args.get("patch"))) != self.approved:
            return Decision("ask", "a person has to approve this exact patch")
        return Decision("allow", "within the agent's permissions")

    async def call(self, agent: str, tool: str, args: dict,
                   run: Callable[[str, dict], Awaitable[str]]) -> tuple[str, bool]:
        """Run the tool if the guard allows it. Returns the answer for the agent, and whether the tool worked."""
        if str(args.get("file", "")).startswith(f"{DTS}/"):  # tools return full paths, so agents use them
            args = args | {"file": args["file"].removeprefix(f"{DTS}/")}
        decision = self.decide(agent, tool, args)
        self.calls[agent] += 1
        shown = json.dumps(args, ensure_ascii=False)
        for secret in secrets():
            shown = shown.replace(secret, "<key>")
        with self.tracer.start_as_current_span(f"execute_tool {tool}", attributes={
                "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": tool, "gen_ai.agent.name": agent,
                "tool.arguments": shown, "guard.decision": decision.action, "guard.reason": decision.reason}) as span:
            if decision.action != "allow":
                answer, worked = f"Stopped by the guard: {decision.reason}.", False
            else:
                try:
                    answer, worked = await run(tool, args), True
                except Exception as error:  # noqa: BLE001 the agent sees the error and can try again
                    answer, worked = f"The tool failed: {error}", False
            span.set_attribute("tool.result", answer[:4000])
            span.set_attribute("tool.worked", worked)
            return answer, worked
