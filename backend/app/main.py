# FastAPI app: the HTTP API the React frontend talks to.
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import Base, engine, get_db, SessionLocal
from app.models import Workflow, Execution
from app.engine import validate_workflow, resolve_approval, recover_stuck
from app.queue import enqueue, worker_loop
from app.seed import seed


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)  # create tables
    with SessionLocal() as db:
        seed(db)
        lost = recover_stuck(db)  # runs killed by a restart -> failed; queued ones -> run again
    threading.Thread(target=worker_loop, daemon=True).start()  # queue worker
    for execution_id in lost:
        enqueue(execution_id)
    yield


app = FastAPI(title="AgentFlow", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class WorkflowIn(BaseModel):
    name: str
    definition: dict


class RunIn(BaseModel):
    input: dict = {}


class ApprovalIn(BaseModel):
    approved: bool


def workflow_dict(w: Workflow):
    return {"id": w.id, "name": w.name, "definition": w.definition}


def execution_dict(ex: Execution, with_nodes=False):
    data = {
        "id": ex.id, "workflow_id": ex.workflow_id, "workflow_name": ex.workflow.name,
        "status": ex.status, "input": ex.input, "error": ex.error,
        "total_tokens": ex.total_tokens, "duration_ms": ex.duration_ms,
        "created_at": ex.created_at.isoformat() + "Z",
    }
    if with_nodes:
        data["nodes"] = [
            {"node_id": r.node_id, "node_type": r.node_type, "status": r.status,
             "output": r.output, "logs": r.logs, "error": r.error, "attempts": r.attempts,
             "tokens": r.tokens, "duration_ms": r.duration_ms}
            for r in ex.node_runs
        ]
    return data


@app.get("/api/workflows")
def list_workflows(db: Session = Depends(get_db)):
    return [workflow_dict(w) for w in db.query(Workflow).order_by(Workflow.id)]


@app.post("/api/workflows")
def create_workflow(body: WorkflowIn, db: Session = Depends(get_db)):
    errors = validate_workflow(body.definition)
    if errors:
        raise HTTPException(422, errors)
    w = Workflow(name=body.name, definition=body.definition)
    db.add(w)
    db.commit()
    return workflow_dict(w)


@app.post("/api/workflows/{workflow_id}/run")
def run_workflow(workflow_id: int, body: RunIn, db: Session = Depends(get_db)):
    if not db.get(Workflow, workflow_id):
        raise HTTPException(404, "workflow not found")
    ex = Execution(workflow_id=workflow_id, input=body.input, status="queued")
    db.add(ex)
    db.commit()
    enqueue(ex.id)
    return execution_dict(ex)


@app.get("/api/executions")
def list_executions(db: Session = Depends(get_db)):
    rows = db.query(Execution).order_by(Execution.id.desc()).limit(50)
    return [execution_dict(ex) for ex in rows]


@app.get("/api/executions/{execution_id}")
def get_execution(execution_id: int, db: Session = Depends(get_db)):
    ex = db.get(Execution, execution_id)
    if not ex:
        raise HTTPException(404, "execution not found")
    return execution_dict(ex, with_nodes=True)


@app.post("/api/executions/{execution_id}/approval")
def approve(execution_id: int, body: ApprovalIn, db: Session = Depends(get_db)):
    ex = db.get(Execution, execution_id)
    if not ex:
        raise HTTPException(404, "execution not found")
    try:
        should_resume = resolve_approval(db, ex, body.approved)
    except ValueError as e:
        raise HTTPException(409, str(e))
    if should_resume:
        enqueue(ex.id)  # continue where we stopped
    return execution_dict(ex)


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    counts = dict(db.query(Execution.status, func.count()).group_by(Execution.status).all())
    total = sum(counts.values())
    avg_ms = db.query(func.avg(Execution.duration_ms)).filter(Execution.status == "completed").scalar()
    tokens = db.query(func.sum(Execution.total_tokens)).scalar()
    return {"total": total, "by_status": counts,
            "avg_duration_ms": int(avg_ms or 0), "total_tokens": int(tokens or 0)}


@app.post("/api/echo")
def echo(body: dict):
    """Fake 'external API' used by the demo workflow's http_post action."""
    return {"received": body}
