"""Analytics computed from persisted execution records only."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

from sqlalchemy import select

from app.models.entities import Execution, ExecutionNode, ReplanningEvent, Request, Strategy, Telemetry


def _filtered(
    db,
    user_id: int,
    date_from: datetime | None,
    date_to: datetime | None,
    strategy_type: str | None,
    model: str | None,
    status: str | None,
) -> list[Execution]:
    q = (
        select(Execution)
        .join(Request, Execution.request_id == Request.id)
        .join(Strategy, Execution.strategy_id == Strategy.id)
        .where(Request.user_id == user_id)
        .order_by(Execution.id)
    )
    if date_from:
        q = q.where(Execution.created_at >= date_from)
    if date_to:
        q = q.where(Execution.created_at <= date_to)
    if strategy_type:
        q = q.where(Strategy.strategy_type == strategy_type)
    if status:
        q = q.where(Execution.status == status)
    rows = db.scalars(q).all()
    if model:
        ids = set(db.scalars(select(Telemetry.execution_id).where(Telemetry.model == model)).all())
        rows = [r for r in rows if r.id in ids]
    return rows


def overview(db, user_id: int, **f) -> dict:
    exs = _filtered(db, user_id=user_id, **f)
    ids = [e.id for e in exs]
    tel = db.scalars(select(Telemetry).where(Telemetry.execution_id.in_(ids))).all() if ids else []
    reps = db.scalars(select(ReplanningEvent).where(ReplanningEvent.execution_id.in_(ids)).order_by(ReplanningEvent.id.desc())).all() if ids else []
    finished = [e for e in exs if e.total_duration is not None and e.status.startswith("completed")]
    tok_by_exec = defaultdict(int)
    llm_tok = 0
    for t in tel:
        tok_by_exec[t.execution_id] += (t.input_tokens or 0) + (t.output_tokens or 0)
        if t.token_source == "provider_reported":
            llm_tok += (t.input_tokens or 0) + (t.output_tokens or 0)
    est_cost = sum(t.estimated_cost or 0 for t in tel)
    unknown_cost = any(t.cost_basis.startswith("unknown") for t in tel)
    return {
        "total_executions": len(exs),
        "successful_executions": sum(1 for e in exs if e.status == "completed"),
        "completed_with_warnings": sum(1 for e in exs if e.status == "completed_with_warnings"),
        "failed_executions": sum(1 for e in exs if e.status == "failed"),
        "cancelled_executions": sum(1 for e in exs if e.status == "cancelled"),
        "success_rate": (sum(1 for e in exs if e.status.startswith("completed")) / len(exs)) if exs else None,
        "avg_execution_ms": (sum(e.total_duration for e in finished) / len(finished)) if finished else None,
        "total_tokens_processed": sum(tok_by_exec.values()),
        "avg_tokens_per_execution": (sum(tok_by_exec.values()) / len(tok_by_exec)) if tok_by_exec else None,
        "llm_tokens_provider_reported": llm_tok,
        "token_note": "Processed tokens are local word-piece counts for deterministic nodes; LLM tokens are provider-reported.",
        "actual_cost_usd": None if unknown_cost else round(sum(t.actual_cost or 0 for t in tel), 6),
        "estimated_cost_usd": round(est_cost, 6),
        "cost_note": "Local components have zero provider cost." + (" Some LLM calls had no configured pricing." if unknown_cost else ""),
        "replanning_events": len(reps),
        "executions_with_replanning": len({r.execution_id for r in reps}),
        "recent_replans": [{"execution_id": r.execution_id, "action": r.action, "reason": r.reason[:220], "timestamp": r.timestamp.isoformat()} for r in reps[:6]],
        "strategy_distribution": dict(Counter(e.strategy.strategy_type for e in exs)),
        "status_distribution": dict(Counter(e.status for e in exs)),
        "model_usage": dict(Counter(t.model for t in tel if t.success)),
    }


def telemetry_series(db, user_id: int, **f) -> list[dict]:
    exs = _filtered(db, user_id=user_id, **f)
    out = []
    for e in exs:
        tel = db.scalars(select(Telemetry).where(Telemetry.execution_id == e.id)).all()
        out.append({"execution_id": e.id, "created_at": e.created_at.isoformat(), "status": e.status, "strategy": e.strategy.name, "strategy_type": e.strategy.strategy_type,
                    "duration_ms": e.total_duration, "tokens": sum((t.input_tokens or 0) + (t.output_tokens or 0) for t in tel),
                    "estimated_cost": round(sum(t.estimated_cost or 0 for t in tel), 6), "actual_cost": round(sum(t.actual_cost or 0 for t in tel), 6),
                    "nodes": len({t.node_id for t in tel}), "retries": sum(1 for t in tel if t.attempt > 1), "failures": sum(1 for t in tel if not t.success),
                    "confidence": e.confidence_state})
    return out


def model_stats(db, user_id: int, **f) -> list[dict]:
    ids = [e.id for e in _filtered(db, user_id=user_id, **f)]
    tel = db.scalars(select(Telemetry).where(Telemetry.execution_id.in_(ids))).all() if ids else []
    agg: dict[str, dict] = {}
    for t in tel:
        a = agg.setdefault(t.model, {"model": t.model, "provider": t.provider, "mode": t.processing_mode, "calls": 0, "failures": 0, "total_ms": 0.0, "tokens": 0})
        a["calls"] += 1
        a["failures"] += 0 if t.success else 1
        a["total_ms"] += t.duration
        a["tokens"] += (t.input_tokens or 0) + (t.output_tokens or 0)
    for a in agg.values():
        a["avg_ms"] = a["total_ms"] / a["calls"]
    return sorted(agg.values(), key=lambda a: -a["calls"])


def strategy_stats(db, user_id: int, **f) -> dict:
    exs = _filtered(db, user_id=user_id, **f)
    agg: dict[str, dict] = {}
    for e in exs:
        a = agg.setdefault(e.strategy.strategy_type, {"strategy_type": e.strategy.strategy_type, "runs": 0, "completed": 0, "total_ms": 0.0, "replans": 0})
        a["runs"] += 1
        a["completed"] += 1 if e.status.startswith("completed") else 0
        a["total_ms"] += e.total_duration or 0
    ids = [e.id for e in exs]
    for r in (db.scalars(select(ReplanningEvent).where(ReplanningEvent.execution_id.in_(ids))).all() if ids else []):
        agg[next(e.strategy.strategy_type for e in exs if e.id == r.execution_id)]["replans"] += 1
    for a in agg.values():
        a["avg_ms"] = a["total_ms"] / a["runs"] if a["runs"] else None
        a["success_rate"] = a["completed"] / a["runs"] if a["runs"] else None
    nodes = db.scalars(select(ExecutionNode).where(ExecutionNode.execution_id.in_(ids))).all() if ids else []
    failures = Counter(n.operator for n in nodes if n.status in ("failed",))
    retried = Counter(n.operator for n in nodes if n.attempts > 1)
    return {"strategies": list(agg.values()), "node_failures": [{"operator": k, "failures": v} for k, v in failures.most_common()],
            "node_retries": [{"operator": k, "retries": v} for k, v in retried.most_common()]}
