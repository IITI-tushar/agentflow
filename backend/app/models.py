# Three tables: Workflow -> Execution -> NodeRun
from datetime import datetime, timezone
from sqlalchemy import String, Integer, Text, JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def now():
    # UTC time without timezone info (works on SQLite and Postgres)
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Workflow(Base):
    __tablename__ = "workflows"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    # {"nodes": [...], "edges": [...]}  (see docs/ARCHITECTURE.md)
    definition: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Execution(Base):
    __tablename__ = "executions"
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = mapped_column(ForeignKey("workflows.id"))
    # queued | running | suspended | completed | failed
    status: Mapped[str] = mapped_column(String(20), default="queued")
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)

    workflow: Mapped[Workflow] = relationship()
    node_runs: Mapped[list["NodeRun"]] = relationship(
        back_populates="execution", order_by="NodeRun.id"
    )


class NodeRun(Base):
    """One row per node per execution. This is the saved 'state'."""
    __tablename__ = "node_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    execution_id: Mapped[int] = mapped_column(ForeignKey("executions.id"))
    node_id: Mapped[str] = mapped_column(String(100))
    node_type: Mapped[str] = mapped_column(String(30))
    # pending | running | waiting_approval | completed | failed | skipped
    status: Mapped[str] = mapped_column(String(20), default="pending")
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    logs: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)

    execution: Mapped[Execution] = relationship(back_populates="node_runs")
