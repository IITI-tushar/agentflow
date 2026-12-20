# Small tests for single functions. No server, no database, no network (except the last test).
# Run:  .venv/bin/python -m pytest -v
import pytest
from app.engine import validate_workflow
from app.nodes import render, run_condition
from app.retrieval import search_embeddings, search_keywords
from app.schemas import parse_answer
from app.security import check_url
from app.errors import NoRetry


def ignore_log(text):
    pass


# ---------- validate_workflow ----------

def test_valid_workflow_has_no_errors():
    definition = {"nodes": [{"id": "a", "type": "trigger"}, {"id": "b", "type": "action"}],
                  "edges": [{"source": "a", "target": "b"}]}
    assert validate_workflow(definition) == []


def test_empty_workflow_is_invalid():
    assert "workflow has no nodes" in validate_workflow({"nodes": [], "edges": []})


def test_duplicate_ids_are_invalid():
    definition = {"nodes": [{"id": "a", "type": "trigger"}, {"id": "a", "type": "action"}], "edges": []}
    assert "node ids must be unique" in validate_workflow(definition)


def test_unknown_node_type_is_invalid():
    errors = validate_workflow({"nodes": [{"id": "a", "type": "magic"}], "edges": []})
    assert len(errors) == 1
    assert "unknown type" in errors[0]


def test_edge_to_missing_node_is_invalid():
    definition = {"nodes": [{"id": "a", "type": "trigger"}], "edges": [{"source": "a", "target": "zzz"}]}
    errors = validate_workflow(definition)
    assert "missing node" in errors[0]


def test_cycle_is_invalid():
    definition = {"nodes": [{"id": "a", "type": "trigger"}, {"id": "b", "type": "action"}],
                  "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]}
    assert "workflow has a cycle" in validate_workflow(definition)


# ---------- render ({{templates}}) ----------

def test_render_fills_input():
    assert render("Hello {{input.name}}", {"input": {"name": "Sam"}}) == "Hello Sam"


def test_render_fills_node_output():
    context = {"input": {}, "triage": {"priority": "HIGH"}}
    assert render("{{triage.priority}}", context) == "HIGH"


def test_render_keeps_unknown_template():
    assert render("{{nothing.here}}", {"input": {}}) == "{{nothing.here}}"


def test_render_works_inside_dicts_and_lists():
    context = {"input": {"x": "1"}}
    assert render({"a": ["{{input.x}}", 5]}, context) == {"a": ["1", 5]}


# ---------- condition node ----------

def test_condition_equals():
    assert run_condition({"left": "HIGH", "right": "HIGH", "operator": "equals"}, {}, ignore_log, 1) == {"result": True}
    assert run_condition({"left": "LOW", "right": "HIGH", "operator": "equals"}, {}, ignore_log, 1) == {"result": False}


def test_condition_contains_ignores_case():
    config = {"left": "The site is DOWN", "right": "down", "operator": "contains"}
    assert run_condition(config, {}, ignore_log, 1) == {"result": True}


def test_condition_greater_than():
    assert run_condition({"left": "5", "right": "3", "operator": "gt"}, {}, ignore_log, 1) == {"result": True}


def test_condition_unknown_operator_raises():
    with pytest.raises(ValueError):
        run_condition({"left": "a", "right": "b", "operator": "banana"}, {}, ignore_log, 1)


# ---------- parse_answer (the AI must answer in JSON) ----------

def test_parse_plain_json():
    result = parse_answer("triage", '{"priority": "HIGH", "reason": "site down"}')
    assert result == {"priority": "HIGH", "reason": "site down"}


def test_parse_json_inside_code_fence():
    answer = 'Here you go:\n```json\n{"priority": "LOW", "reason": "question"}\n```'
    assert parse_answer("triage", answer)["priority"] == "LOW"


def test_parse_rejects_plain_text():
    with pytest.raises(ValueError):
        parse_answer("triage", "PRIORITY: HIGH")


def test_parse_rejects_invented_priority():
    with pytest.raises(ValueError):
        parse_answer("triage", '{"priority": "URGENT", "reason": "x"}')


def test_parse_rejects_missing_reason():
    with pytest.raises(ValueError):
        parse_answer("triage", '{"priority": "HIGH"}')


# ---------- check_url (blocks internal addresses) ----------

def test_local_host_is_allowed():
    check_url("http://localhost:8000/api/echo")
    check_url("http://127.0.0.1:9999/x")


def test_cloud_metadata_address_is_blocked():
    with pytest.raises(NoRetry):
        check_url("http://169.254.169.254/latest/meta-data")


def test_random_host_is_blocked():
    with pytest.raises(NoRetry):
        check_url("https://evil.example.com/steal")


# ---------- search ----------

def test_keyword_search_finds_refund_line():
    hits = search_keywords("refund within how many days", k=3)
    assert hits[0][1] == "refund_policy.txt"


def test_keyword_search_returns_nothing_for_nonsense():
    assert search_keywords("zzzz qqqq", k=3) == []


# This one loads the embedding model (about 70 MB, downloaded once, then cached).
def test_embedding_search_understands_meaning():
    # the query has no word 'refund' in it, so keyword search would struggle here
    hits = search_embeddings("I want my money back", k=3)
    files = [filename for _, filename, _ in hits]
    assert "refund_policy.txt" in files  # top 3 (support_policy also mentions refunds, so not always first)
