# The execution runtime. This is the heart of the project.
#
# How it works (read top to bottom):
#   1. Make one NodeRun row per node (all "pending").
#   2. Loop: find nodes whose parents are all finished -> run them.
#   3. After every node, commit to the DB  (= saved state).
#   4. Approval node -> status "waiting_approval", execution "suspended".
#      Later a human approves -> we call run_execution again and it
#      continues, because finished nodes are already saved in the DB.
import time
from app.database import SessionLocal
from app.errors import NoRetry
from app.models import Execution, NodeRun
from app.nodes import HANDLERS, NODE_TYPES, render

FINISHED = ("completed", "skipped", "failed")


def validate_workflow(definition: dict) -> list[str]:
    """Returns a list of problems (empty list = valid)."""
    errors = []
    nodes = definition.get("nodes", [])
    edges = definition.get("edges", [])
    ids = [n.get("id") for n in nodes]
    if not nodes:
        errors.append("workflow has no nodes")
    if len(ids) != len(set(ids)):
        errors.append("node ids must be unique")
    for n in nodes:
        if n.get("type") not in NODE_TYPES:
            errors.append(f"node {n.get('id')}: unknown type {n.get('type')}")
    for e in edges:
        if e.get("source") not in ids or e.get("target") not in ids:
            errors.append(f"edge {e} points to a missing node")
    # cycle check: keep removing nodes that have no parents
    parents = {i: {e["source"] for e in edges if e.get("target") == i} for i in ids}
    while parents:
        free = [i for i, p in parents.items() if not p]
        if not free:
            errors.append("workflow has a cycle")
            break
        for i in free:
            del parents[i]
        for p in parents.values():
            p.difference_update(free)
    return errors


def run_execution(execution_id: int):
    """Entry point used by the queue worker. Never raises."""
    db = SessionLocal()
    try:
        _run(db, execution_id)
    except Exception as e:  # last safety net
        db.rollback()
        ex = db.get(Execution, execution_id)
        ex.status, ex.error = "failed", f"Engine error: {e}"
        db.commit()
    finally:
        db.close()


def recover_stuck(db) -> list[int]:
    """Call once at startup. Returns ids that are still 'queued' (their queue message may be lost)."""
    for ex in db.query(Execution).filter(Execution.status == "running"):
        for r in ex.node_runs:
            if r.status == "running":
                r.status, r.error = "failed", "Server restarted"
        _fail(db, ex, "Server restarted while this was running")
    return [ex.id for ex in db.query(Execution).filter(Execution.status == "queued")]


def _run(db, execution_id):
    # Claim the job: only one worker can flip queued -> running, a duplicate message does nothing.
    claimed = db.query(Execution).filter(
        Execution.id == execution_id, Execution.status == "queued"
    ).update({"status": "running"})
    db.commit()
    if not claimed:
        return
    ex = db.get(Execution, execution_id)
    started = time.time()
    definition = ex.workflow.definition
    nodes = definition["nodes"]
    edges = definition.get("edges", [])

    # step 1: create node rows (only the first time)
    if not ex.node_runs:
        for n in nodes:
            db.add(NodeRun(execution_id=ex.id, node_id=n["id"], node_type=n["type"]))
        db.commit()
        db.refresh(ex)
    runs = {r.node_id: r for r in ex.node_runs}

    # context = everything finished nodes produced (used by {{templates}})
    context = {"input": ex.input}
    for r in runs.values():
        if r.status == "completed":
            context[r.node_id] = r.output

    # step 2: keep running ready nodes until nothing more can run
    progressed = True
    while progressed:
        progressed = False
        for node in nodes:
            run = runs[node["id"]]
            if run.status != "pending":
                continue
            incoming = [e for e in edges if e["target"] == node["id"]]
            if any(runs[e["source"]].status not in FINISHED for e in incoming):
                continue  # a parent is not done yet

            # run only if at least one incoming edge is "active"
            if incoming and not any(_edge_active(e, runs) for e in incoming):
                run.status = "skipped"
                db.commit()
                progressed = True
                continue

            progressed = True
            if node["type"] == "approval":
                _wait_for_approval(db, run, node, context)
                continue

            _execute_node(db, ex, run, node, context)
            if run.status == "failed":
                _fail(db, ex, f"Node '{run.node_id}' failed: {run.error}")
                ex.duration_ms += int((time.time() - started) * 1000)
                db.commit()
                return
            context[run.node_id] = run.output

    # step 3: decide final status
    waiting = any(r.status == "waiting_approval" for r in runs.values())
    ex.status = "suspended" if waiting else "completed"
    ex.duration_ms += int((time.time() - started) * 1000)  # human waiting time not counted
    db.commit()


def _edge_active(edge, runs):
    parent = runs[edge["source"]]
    if parent.status != "completed":
        return False
    branch = edge.get("branch")  # "true" / "false" for condition nodes
    if branch is None:
        return True
    return parent.output.get("result") == (branch == "true")


def _add_log(db, run, text):
    run.logs = run.logs + [text]  # new list so SQLAlchemy sees the change
    db.commit()


def _wait_for_approval(db, run, node, context):
    message = render(node.get("config", {}), context).get("message", "Approve?")
    run.status = "waiting_approval"
    run.logs = run.logs + [f"Waiting for human approval: {message}"]
    db.commit()


def _execute_node(db, ex, run, node, context):
    """Run one node with automatic retries."""
    config = render(node.get("config", {}), context)
    # actions can have side effects (e.g. POST), so they are NOT retried unless the workflow asks
    default_retries = 0 if node["type"] == "action" else 2
    retries = int(node.get("config", {}).get("retries", default_retries))
    delay = float(node.get("config", {}).get("retry_delay", 1))
    handler = HANDLERS[node["type"]]
    log = lambda text: _add_log(db, run, text)

    run.status = "running"
    db.commit()
    started = time.time()
    for attempt in range(1, retries + 2):
        run.attempts = attempt
        try:
            run.output = handler(config, context, log, attempt)
            run.tokens = run.output.get("tokens", 0)
            ex.total_tokens += run.tokens
            run.status = "completed"
            break
        except Exception as e:
            run.error = str(e)
            log(f"Attempt {attempt} failed: {e}")
            run.status = "failed"
            if isinstance(e, NoRetry):
                break  # retrying cannot help
            if attempt <= retries:
                time.sleep(delay)
    if run.status == "completed":
        run.error = None
    run.duration_ms = int((time.time() - started) * 1000)
    db.commit()


def _fail(db, ex, message):
    ex.status, ex.error = "failed", message
    for r in ex.node_runs:
        if r.status in ("pending", "waiting_approval"):
            r.status = "skipped"
    db.commit()


def resolve_approval(db, ex: Execution, approved: bool) -> bool:
    """Called by the API. Returns True if the execution should be queued again."""
    waiting = [r for r in ex.node_runs if r.status == "waiting_approval"]
    if ex.status != "suspended" or not waiting:
        raise ValueError("this execution is not waiting for approval")
    # Claim it: if two people click at the same time, only one gets past this line.
    claimed = db.query(Execution).filter(
        Execution.id == ex.id, Execution.status == "suspended"
    ).update({"status": "queued"})
    db.commit()
    if not claimed:
        raise ValueError("this execution is not waiting for approval")
    db.refresh(ex)
    for run in waiting:
        run.logs = run.logs + [f"Human {'APPROVED' if approved else 'REJECTED'}"]
        if approved:
            run.status, run.output = "completed", {"approved": True}
        else:
            run.status, run.error, run.output = "failed", "Rejected by human", {"approved": False}
    if not approved:
        _fail(db, ex, "Rejected by human")
        return False
    db.commit()  # status is already "queued" (set when we claimed it)
    return True
