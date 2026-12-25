import asyncio
import json

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from mcp import Client

from siliconscout import agents, server
from siliconscout.ontology import DTS

RULE = 'SELECT ?source WHERE { ?s a ss:Supply ; ss:name "vdda-phy" ; ss:source ?source }'
ONE, TWO = f"{DTS}/one.dts:4", f"{DTS}/two.dts:4"


class ScriptedModel(FakeMessagesListChatModel):
    """Plays back fixed answers, and records what each agent was shown."""

    offered: list
    prompts: list

    def bind_tools(self, tools, **kwargs):
        self.offered.append([getattr(tool, "name", None) or tool.__name__ for tool in tools])
        return self

    def _generate(self, messages, *args, **kwargs):
        self.prompts.append(messages)
        return super()._generate(messages, *args, **kwargs)


def use(tool, **args):
    return AIMessage("", tool_calls=[{"name": tool, "args": args, "id": "call"}])


LOOK = use("query_ontology", sparql=RULE)  # shows both places


def verdict(*sources, answer="likely_mistake"):
    return use("Verdict", verdict=answer, reason="because", sources=list(sources))


def hunt(*answers, limit=5):
    model = ScriptedModel(responses=list(answers), offered=[], prompts=[])

    async def run():
        async with Client(server.mcp) as client:
            graph = await agents.build_graph(model, client)
            return await graph.ainvoke({"case_id": "case01", "limit": limit})
    return asyncio.run(run()), model


def test_scout_writes_a_rule_and_investigator_judges_each_finding(graph_file):
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"),
                     LOOK, verdict(ONE, TWO), LOOK, verdict(ONE, answer="not_a_mistake"))
    assert result["rule"] == RULE
    assert [f["source"] for f in result["findings"]] == [ONE, TWO]
    assert [(v["finding"]["source"], v["verdict"]) for v in result["verdicts"]] == [
        (ONE, "likely_mistake"), (TWO, "not_a_mistake")]


def test_each_agent_gets_only_the_tools_and_the_case_it_needs(graph_file):
    _, model = hunt(use("run_rule", sparql=RULE), AIMessage("done"), verdict(ONE), verdict(TWO))
    assert model.offered == [["query_ontology", "run_rule"], ["query_ontology", "Verdict"]]
    shown = str(model.prompts)
    assert "c0ea3b6339881c2a5fff0830557b1279d9681036" in shown  # case01
    assert not any(f"case{n:02}" in shown for n in range(2, 21))


def test_scout_sees_its_error_and_the_last_working_rule_is_kept(graph_file):
    result, model = hunt(use("run_rule", sparql=RULE), use("run_rule", sparql="SELECT nonsense"), AIMessage("done"),
                         verdict(ONE), verdict(TWO))
    assert "Query refused" in str(model.prompts[2])
    assert result["rule"] == RULE


def test_no_rule_means_no_findings_and_no_verdicts(graph_file):
    result, _ = hunt(AIMessage("I give up"))
    assert (result["rule"], result["findings"], result["verdicts"]) == ("", [], [])


def test_only_the_first_findings_are_judged_up_to_the_limit(graph_file):
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"), verdict(ONE), limit=1)
    assert (len(result["findings"]), len(result["verdicts"])) == (2, 1)


def test_a_verdict_that_cites_a_place_no_tool_returned_is_not_trusted(graph_file):
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"), verdict("made/up.dts:1"), limit=1)
    assert result["verdicts"][0]["verdict"] == "unsure"
    assert "made/up.dts:1" in result["verdicts"][0]["reason"]


def test_a_verdict_needs_evidence_beyond_the_finding_itself(graph_file):
    label = "vreg_l3"  # a tool returned it, but it is not a place that a person can open
    show_label = use("query_ontology", sparql="SELECT ?l WHERE { ?r ss:label ?l }")
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"),
                     LOOK, verdict(ONE), show_label, verdict(TWO, label))
    assert [v["verdict"] for v in result["verdicts"]] == ["unsure", "unsure"]
    assert "nothing beyond the finding" in result["verdicts"][0]["reason"]


def test_an_honest_unsure_needs_no_evidence(graph_file):
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"), verdict(answer="unsure"), limit=1)
    assert result["verdicts"][0]["reason"] == "because"


def test_a_verdict_without_evidence_or_in_the_wrong_shape_is_unsure(graph_file):
    no_sources = use("Verdict", verdict="likely_mistake", reason="trust me", sources=[])
    wrong_shape = use("Verdict", verdict="maybe")
    result, _ = hunt(use("run_rule", sparql=RULE), AIMessage("done"), no_sources, wrong_shape)
    assert [v["verdict"] for v in result["verdicts"]] == ["unsure", "unsure"]


def test_an_agent_that_never_finishes_is_stopped(graph_file, monkeypatch):
    monkeypatch.setattr(agents, "MAX_STEPS", 3)
    result, model = hunt(use("run_rule", sparql=RULE), AIMessage("done"),
                         *[use("query_ontology", sparql=RULE) for _ in range(10)], limit=1)
    assert result["verdicts"][0]["verdict"] == "unsure"
    assert len(model.prompts) == 2 + 3


def test_the_command_lets_an_agent_use_all_its_steps_and_shows_them(graph_file, tmp_path, capsys):
    model = ScriptedModel(responses=[*[use("run_rule", sparql=RULE) for _ in range(agents.MAX_STEPS - 1)],
                                     AIMessage("done"), LOOK, verdict(TWO)], offered=[], prompts=[])
    asyncio.run(agents.hunt(model, server.mcp, "case01", limit=1, saved=tmp_path / "runs.sqlite"))
    shown = capsys.readouterr()
    assert '"likely_mistake"' in shown.out
    assert shown.err.count("run_rule") == agents.MAX_STEPS - 1


def test_a_rule_written_in_the_last_step_still_counts(graph_file, monkeypatch):
    monkeypatch.setattr(agents, "MAX_STEPS", 2)
    result, model = hunt(use("query_ontology", sparql=RULE), use("run_rule", sparql=RULE), LOOK, verdict(TWO), limit=1)
    assert result["rule"] == RULE
    assert result["verdicts"][0]["verdict"] == "likely_mistake"
    assert len(model.prompts) == 4


def test_an_agent_is_told_how_many_replies_it_has_left(graph_file, monkeypatch):
    monkeypatch.setattr(agents, "MAX_STEPS", 3)
    _, model = hunt(use("query_ontology", sparql=RULE), AIMessage("I give up"))
    assert ["3 replies left" in model.prompts[0][0].text, "2 replies left" in model.prompts[1][0].text] == [True, True]
    assert "3 replies left" not in model.prompts[1][0].text


class BusyModel(ScriptedModel):
    """Raises instead of answering when the script says "busy", like Gemini's 503 errors."""

    def _generate(self, messages, *args, **kwargs):
        reply = super()._generate(messages, *args, **kwargs)
        if reply.generations[0].message.content == "busy":
            raise ConnectionError("503")
        return reply


def test_a_stopped_run_continues_where_it_was_and_a_finished_one_starts_again(graph_file, tmp_path, capsys):
    def run(*answers):
        model = BusyModel(responses=list(answers), offered=[], prompts=[])
        try:
            asyncio.run(agents.hunt(model, server.mcp, "case01", limit=2, saved=tmp_path / "runs.sqlite"))
        except (ConnectionError, ExceptionGroup):  # the MCP client may wrap the error
            assert answers[-1].content == "busy"
        return len(model.prompts), capsys.readouterr()

    busy = AIMessage("busy")
    calls, shown = run(use("query_ontology", sparql=RULE), use("run_rule", sparql=RULE), busy)  # Scout is cut off
    assert calls == 3 and "run the same command" in shown.err

    calls, shown = run(AIMessage("done"), LOOK, verdict(TWO), busy)  # Scout goes on, then the Investigator is cut off
    assert calls == 4 and json.dumps(RULE) in shown.out and "likely_mistake" in shown.out

    calls, shown = run(LOOK, verdict(ONE, answer="not_a_mistake"))  # only the last finding is left, earlier results are shown again
    assert calls == 2
    assert json.dumps(RULE) in shown.out and "likely_mistake" in shown.out and "not_a_mistake" in shown.out

    calls, shown = run(AIMessage("I give up"))  # finished runs are not continued
    assert calls == 1 and "likely_mistake" not in shown.out


def test_the_key_is_read_from_the_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("KEPT", "old")
    (tmp_path / ".env").write_text('# note\n\nGEMINI_API_KEY = "abc="\nKEPT=new\n')
    agents.read_env(tmp_path / ".env")
    assert (agents.os.environ.pop("GEMINI_API_KEY"), agents.os.environ["KEPT"]) == ("abc=", "old")
