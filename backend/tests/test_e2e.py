# End-to-end tests: real API + real queue worker + real database (temp SQLite file).
# conftest.py sets the temp database and the mock LLM before this file is imported.
# Run:  .venv/bin/python -m pytest -v
import os
import time

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


# tiny fake "external API" for the http_post action to call
class FakeApi(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/bad":
            self.send_response(404)  # pretend the URL is wrong
        else:
            self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True}).encode())

    def log_message(self, *args):
        pass


fake_server = HTTPServer(("127.0.0.1", 0), FakeApi)
threading.Thread(target=fake_server.serve_forever, daemon=True).start()

# must be set BEFORE importing the app
os.environ["SELF_URL"] = f"http://127.0.0.1:{fake_server.server_port}"

import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:  # runs startup: tables, seed data, worker thread
        yield c


def workflow_id(client, word):
    return next(w["id"] for w in client.get("/api/workflows").json() if word in w["name"])


def wait_for(client, ex_id, statuses, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        ex = client.get(f"/api/executions/{ex_id}").json()
        if ex["status"] in statuses:
            return ex
        time.sleep(0.3)
    raise AssertionError(f"timeout, last status: {ex['status']}")


def node(ex, node_id):
    return next(n for n in ex["nodes"] if n["node_id"] == node_id)


def test_low_priority_runs_without_approval(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "How do I change my password?"}}).json()
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert ex["status"] == "completed"
    assert node(ex, "auto_reply")["status"] == "completed"
    assert node(ex, "manager_ok")["status"] == "skipped"   # other branch skipped
    assert node(ex, "escalate")["status"] == "skipped"
    assert ex["total_tokens"] > 0
    assert node(ex, "triage")["tokens"] > 0
    assert "Tool result" in " ".join(node(ex, "triage")["logs"])  # agent used a tool


def test_high_priority_waits_then_approve_resumes(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "Checkout is down, urgent!"}}).json()
    ex = wait_for(client, ex["id"], ["suspended", "failed", "completed"])
    assert ex["status"] == "suspended"
    assert node(ex, "manager_ok")["status"] == "waiting_approval"
    assert node(ex, "escalate")["status"] == "pending"

    client.post(f"/api/executions/{ex['id']}/approval", json={"approved": True})
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert ex["status"] == "completed", ex["error"]
    assert node(ex, "escalate")["status"] == "completed"
    assert node(ex, "auto_reply")["status"] == "skipped"
    assert node(ex, "triage")["attempts"] == 1  # earlier nodes were NOT re-run


def test_reject_fails_execution(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "Server crash!"}}).json()
    wait_for(client, ex["id"], ["suspended"])
    client.post(f"/api/executions/{ex['id']}/approval", json={"approved": False})
    ex = client.get(f"/api/executions/{ex['id']}").json()
    assert ex["status"] == "failed"
    assert "Rejected" in ex["error"]
    assert node(ex, "escalate")["status"] == "skipped"


def test_approving_twice_is_rejected(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "password reset"}}).json()
    wait_for(client, ex["id"], ["completed"])
    r = client.post(f"/api/executions/{ex['id']}/approval", json={"approved": True})
    assert r.status_code == 409


def test_retries_then_success(client):
    wid = workflow_id(client, "Flaky")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {}}).json()
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert ex["status"] == "completed"
    assert node(ex, "flaky_step")["attempts"] == 3  # failed twice, 3rd worked


def test_failure_after_all_retries(client):
    definition = {"nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "bad", "type": "action", "config": {"kind": "log", "fail_first_n": 99, "retries": 1, "retry_delay": 0}},
        {"id": "after", "type": "action", "config": {"kind": "log", "message": "never"}},
    ], "edges": [{"source": "start", "target": "bad"}, {"source": "bad", "target": "after"}]}
    wid = client.post("/api/workflows", json={"name": "Always fails", "definition": definition}).json()["id"]
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {}}).json()
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert ex["status"] == "failed"
    assert node(ex, "bad")["attempts"] == 2
    assert node(ex, "after")["status"] == "skipped"


def test_summarizer_reads_document(client):
    wid = workflow_id(client, "Summarizer")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"filename": "refund_policy.txt"}}).json()
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert ex["status"] == "completed"
    assert "30 days" in node(ex, "summarize")["output"]["output"]


def test_invalid_workflow_rejected(client):
    cycle = {"nodes": [{"id": "a", "type": "trigger"}, {"id": "b", "type": "action"}],
             "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]}
    assert client.post("/api/workflows", json={"name": "x", "definition": cycle}).status_code == 422
    unknown = {"nodes": [{"id": "a", "type": "magic"}], "edges": []}
    assert client.post("/api/workflows", json={"name": "x", "definition": unknown}).status_code == 422


def test_stats(client):
    s = client.get("/api/stats").json()
    assert s["total"] >= 6
    assert s["by_status"]["completed"] >= 1
    assert s["total_tokens"] > 0


# ---------- new tests ----------

def run_workflow_and_wait(client, definition, name):
    wid = client.post("/api/workflows", json={"name": name, "definition": definition}).json()["id"]
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {}}).json()
    return wait_for(client, ex["id"], ["completed", "failed"])


def test_triage_answer_is_structured_json(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "Checkout is down!"}}).json()
    ex = wait_for(client, ex["id"], ["suspended", "completed", "failed"])
    out = node(ex, "triage")["output"]
    assert out["priority"] == "HIGH"
    assert "reason" in out
    assert node(ex, "is_high")["output"]["result"] is True


def test_agent_with_unknown_schema_fails(client):
    # the workflow asks for a schema we do not have, so the node must fail (not crash the engine)
    definition = {"nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "ask", "type": "agent", "config": {
            "prompt": "hello", "schema": "does_not_exist", "retries": 0}},
    ], "edges": [{"source": "start", "target": "ask"}]}
    ex = run_workflow_and_wait(client, definition, "Bad schema")
    assert ex["status"] == "failed"
    assert node(ex, "ask")["attempts"] == 1


def test_approving_twice_quickly_resumes_only_once(client):
    wid = workflow_id(client, "Triage")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {"ticket": "Server crash!"}}).json()
    wait_for(client, ex["id"], ["suspended"])
    first = client.post(f"/api/executions/{ex['id']}/approval", json={"approved": True})
    second = client.post(f"/api/executions/{ex['id']}/approval", json={"approved": True})
    assert first.status_code == 200
    assert second.status_code == 409
    ex = wait_for(client, ex["id"], ["completed", "failed"])
    assert node(ex, "escalate")["attempts"] == 1  # the action ran once, not twice


def test_http_post_is_not_retried_on_404(client):
    definition = {"nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "post", "type": "action", "config": {
            "kind": "http_post", "url": "/bad", "retries": 3, "retry_delay": 0}},
    ], "edges": [{"source": "start", "target": "post"}]}
    ex = run_workflow_and_wait(client, definition, "Post 404")
    assert ex["status"] == "failed"
    assert node(ex, "post")["attempts"] == 1  # 404 means retrying is pointless


def test_actions_are_not_retried_by_default(client):
    definition = {"nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "boom", "type": "action", "config": {"kind": "log", "fail_first_n": 1}},
    ], "edges": [{"source": "start", "target": "boom"}]}
    ex = run_workflow_and_wait(client, definition, "No default retry")
    assert ex["status"] == "failed"
    assert node(ex, "boom")["attempts"] == 1


def test_http_post_to_blocked_host_is_refused(client):
    definition = {"nodes": [
        {"id": "start", "type": "trigger"},
        {"id": "post", "type": "action", "config": {
            "kind": "http_post", "url": "http://169.254.169.254/latest/meta-data", "retries": 3}},
    ], "edges": [{"source": "start", "target": "post"}]}
    ex = run_workflow_and_wait(client, definition, "Blocked host")
    assert ex["status"] == "failed"
    assert "ALLOWED_HOSTS" in node(ex, "post")["error"]
    assert node(ex, "post")["attempts"] == 1


def test_restart_recovery(client):
    from app.database import SessionLocal
    from app.engine import recover_stuck
    from app.models import Execution
    from app.queue import enqueue

    wid = workflow_id(client, "Flaky")
    db = SessionLocal()
    stuck = Execution(workflow_id=wid, input={}, status="running")  # the server died while running
    lost = Execution(workflow_id=wid, input={}, status="queued")    # queue message got lost
    db.add(stuck)
    db.add(lost)
    db.commit()
    stuck_id, lost_id = stuck.id, lost.id

    to_run = recover_stuck(db)
    db.close()
    assert lost_id in to_run
    assert stuck_id not in to_run
    assert client.get(f"/api/executions/{stuck_id}").json()["status"] == "failed"

    enqueue(lost_id)
    ex = wait_for(client, lost_id, ["completed", "failed"])
    assert ex["status"] == "completed"


def test_same_job_twice_runs_once(client):
    from app.engine import run_execution
    wid = workflow_id(client, "Flaky")
    ex = client.post(f"/api/workflows/{wid}/run", json={"input": {}}).json()
    wait_for(client, ex["id"], ["completed"])
    run_execution(ex["id"])  # a duplicate queue message arrives later
    ex = client.get(f"/api/executions/{ex['id']}").json()
    assert node(ex, "flaky_step")["attempts"] == 3  # nothing ran again
