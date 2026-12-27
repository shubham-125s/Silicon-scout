import pytest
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


def test_bedrock_is_only_used_when_asked_for(monkeypatch):
    pytest.importorskip("langchain_openai")
    monkeypatch.setenv("BEDROCK_API_KEY", "not-a-key")
    model, name = evaluate_scout.bedrock()
    assert name == "deepseek.v3.2" and "bedrock" in str(model.openai_api_base)
    assert "not-a-key" not in repr(model)


def test_bedrock_needs_a_key(monkeypatch):
    monkeypatch.setattr(evaluate_scout, "read_env", lambda path: None)
    monkeypatch.delenv("BEDROCK_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="BEDROCK_API_KEY"):
        evaluate_scout.bedrock()


def test_the_cost_is_counted_from_the_saved_runs():
    row = {"tokens": {"input_tokens": 1_000_000, "output_tokens": 1_000_000}}
    assert evaluate_scout.dollars([row, row]) == pytest.approx(2 * (0.62 + 1.85))


def test_no_run_starts_once_the_spending_limit_is_reached(tmp_path, monkeypatch):
    rows = [{"system": "old", "case": "case01", "run": 1, "tokens": {"input_tokens": 9_000_000, "output_tokens": 0}}]
    assert evaluate_scout.next_runs(rows, limit=5.0) == []
    assert len(evaluate_scout.next_runs(rows, limit=None)) == 31  # Gemini is free


def test_experiment_7_has_its_own_runs_and_limit(tmp_path):
    todo = evaluate_scout.next_runs([], evaluate_scout.LIMITS["empty"], evaluate_scout.PLANS["empty"])
    assert len(todo) == 12 and {system for system, _, _ in todo} == {"empty rules do not count"}
    assert evaluate_scout.LIMITS["empty"] == 1.0 and evaluate_scout.RUNS["empty"] != evaluate_scout.RUNS["bedrock"]
