# Example workflows, added once when the database is empty.
from app.models import Workflow
from app.prompts import TRIAGE_V2

TRIAGE = {
    "nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "triage", "type": "agent", "config": {
            "system": TRIAGE_V2,
            "prompt": "Ticket: {{input.ticket}}",
            "schema": "triage",
            "tools": ["search_docs"]}},
        {"id": "is_high", "type": "condition", "config": {
            "left": "{{triage.priority}}", "operator": "equals", "right": "HIGH"}},
        {"id": "manager_ok", "type": "approval", "config": {
            "message": "High priority ticket: {{input.ticket}}. Escalate to on-call?"}},
        {"id": "escalate", "type": "action", "config": {
            "kind": "http_post", "url": "/api/echo",
            "body": {"escalated": "{{input.ticket}}"}}},
        {"id": "auto_reply", "type": "action", "config": {
            "kind": "log", "message": "Low priority. Auto-reply sent for: {{input.ticket}}"}},
    ],
    "edges": [
        {"source": "start", "target": "triage"},
        {"source": "triage", "target": "is_high"},
        {"source": "is_high", "target": "manager_ok", "branch": "true"},
        {"source": "manager_ok", "target": "escalate"},
        {"source": "is_high", "target": "auto_reply", "branch": "false"},
    ],
}

SUMMARIZE = {
    "nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "summarize", "type": "agent", "config": {
            "system": "Read the document with the tool, then summarize it in 2 sentences.",
            "prompt": "Summarize the file {{input.filename}}",
            "tools": ["read_document", "search_docs"]}},
        {"id": "done", "type": "action", "config": {
            "kind": "log", "message": "Summary ready: {{summarize.output}}"}},
    ],
    "edges": [
        {"source": "start", "target": "summarize"},
        {"source": "summarize", "target": "done"},
    ],
}

FLAKY = {
    "nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "flaky_step", "type": "action", "config": {
            "kind": "log", "message": "I finally worked!",
            "fail_first_n": 2, "retries": 2, "retry_delay": 1}},
    ],
    "edges": [{"source": "start", "target": "flaky_step"}],
}


def seed(db):
    if db.query(Workflow).count() > 0:
        return
    db.add(Workflow(name="Support Ticket Triage (agent + approval)", definition=TRIAGE))
    db.add(Workflow(name="Document Summarizer (agent + tools)", definition=SUMMARIZE))
    db.add(Workflow(name="Flaky Step (retry demo)", definition=FLAKY))
    db.commit()
