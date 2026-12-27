from langchain_core.messages import AIMessage
from test_workshop import PLACE, RULE

from siliconscout import evaluate_scout


def test_the_places_of_a_rule(swapped):
    assert evaluate_scout.places(RULE) == ({PLACE}, "")


def test_a_rule_that_cannot_count_says_why(swapped):
    assert evaluate_scout.places("") == (set(), "no rule")
    assert evaluate_scout.places("SELECT")[1].startswith("Query refused")
    named = 'SELECT ?source WHERE { ?b ss:label "usb_1" ; ss:source ?source }'
    assert evaluate_scout.places(named) == (set(), "depends on a name")


def test_the_reply_of_the_first_rule():
    def reply(tool):
        return AIMessage("", tool_calls=[{"name": tool, "args": {}, "id": "1"}])
    assert evaluate_scout.first_rule([reply("query_ontology"), reply("run_rule"), reply("run_rule")]) == 2
    assert evaluate_scout.first_rule([reply("query_ontology")]) is None


def test_old_and_new_take_turns():
    turns = [(system, case) for system, case, _ in evaluate_scout.PLAN]
    assert len(turns) == 32 and turns[:3] == [("old", "case01"), ("new", "case01"), ("plain LLM", "case01")]
    assert turns.count(("old", "case01")) == turns.count(("new", "case01")) == turns.count(("plain LLM", "case01")) == 8
