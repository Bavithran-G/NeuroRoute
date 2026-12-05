"""HTTP API. Business logic lives in services/; routes only validate, persist and serialise."""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request as FastAPIRequest, Response, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api import serialize as ser
from app.core.config import settings
from app.core.security import client_ip, rate_limiter
from app.database.session import SessionLocal, get_db
from app.models.entities import (
    Attachment, Capability, Execution, ExecutionEvent, ExecutionNode, ModelProvider, NodePayload, ReplanningEvent, Request, Strategy, Telemetry,
    User, ValidationResult, utcnow,
)
from app.schemas.core import CompareBody, ExecutionCreate, Preferences, TaskInterpretation
from app.services import auth, workflow
from app.services.capabilities.catalog import capability_status, components, discover_components, provider_status, run_provider_check
from app.services.intelligence import strategy_comparator
from app.services.intelligence.explainability import explain_execution
from app.services.orchestration import engine
from app.services.orchestration.graph import GraphValidationError, validate_spec
from app.services.telemetry import analytics

router = APIRouter(prefix="/api")
KIND = {".pdf": "pdf", ".txt": "text", ".md": "text", ".csv": "csv"}
TERMINAL_EXEC = {"completed", "completed_with_warnings", "failed", "cancelled"}


def _404(what: str):
    raise HTTPException(status_code=404, detail=f"{what} not found")


def _user_request(db: Session, user: User, rid: int) -> Request:
    r = db.get(Request, rid)
    if not r or r.user_id != user.id:
        _404("request")
    return r


def _strategy(db: Session, user: User, sid: int) -> Strategy:
    s = db.get(Strategy, sid)
    if not s or s.request.user_id != user.id:
        _404("strategy")
    return s


def _execution(db: Session, user: User, eid: int) -> Execution:
    e = db.get(Execution, eid)
    if not e or e.request.user_id != user.id:
        _404("execution")
    return e


def _user_dto(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "is_demo": bool(u.is_demo)}


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=auth.SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=auth.SESSION_TTL_DAYS * 86400,
        path="/",
    )


class RegisterBody(BaseModel):
    name: str
    email: str
    password: str


class LoginBody(BaseModel):
    email: str
    password: str


# ------------------------------------------------------------------ auth
@router.post("/auth/register", status_code=201)
def register(body: RegisterBody, request: FastAPIRequest, response: Response, db: Session = Depends(get_db)):
    rate_limiter.check(f"reg:{client_ip(request)}", max_requests=10, window_seconds=60)
    user = auth.register_user(db, body.name, body.email, body.password)
    tok = auth.create_session(db, user.id)
    db.commit()
    _set_session_cookie(response, tok)
    return {"user": _user_dto(user), "token": tok}


@router.post("/auth/login")
def login(body: LoginBody, request: FastAPIRequest, response: Response, db: Session = Depends(get_db)):
    rate_limiter.check(f"login:{client_ip(request)}", max_requests=15, window_seconds=60)
    user = auth.authenticate_user(db, body.email, body.password)
    tok = auth.create_session(db, user.id)
    db.commit()
    _set_session_cookie(response, tok)
    return {"user": _user_dto(user), "token": tok}


@router.post("/auth/demo", status_code=201)
def demo_login(request: FastAPIRequest, response: Response, db: Session = Depends(get_db)):
    rate_limiter.check(f"demo:{client_ip(request)}", max_requests=10, window_seconds=60)
    user = auth.create_demo_user(db)
    tok = auth.create_session(db, user.id)
    db.commit()
    _set_session_cookie(response, tok)
    return {"user": _user_dto(user), "token": tok}


@router.post("/auth/logout")
def logout(request: FastAPIRequest, response: Response, db: Session = Depends(get_db)):
    tok = auth.extract_token(request)
    auth.revoke_session(db, tok)
    db.commit()
    response.delete_cookie(key=auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(user: User = Depends(auth.require_user)):
    return {"user": _user_dto(user)}


# ------------------------------------------------------------------ system
@router.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat() + "Z"}


@router.get("/samples")
def samples():
    out = []
    for p in sorted(settings.sample_dir.glob("*")):
        if p.suffix.lower() in KIND:
            out.append({"name": p.name, "kind": KIND[p.suffix.lower()], "size_bytes": p.stat().st_size,
                        "label": "Synthetic sample written for this demo (not a real publication)" if "synthetic" in p.name else "Sample file"})
    return out


# ------------------------------------------------------------------ requests
@router.post("/requests", status_code=201)
async def create_request(
    request_text: str = Form(..., min_length=5, max_length=8000),
    output_requirements: str | None = Form(None, max_length=2000),
    preferences: str = Form("{}"),
    sample: str | None = Form(None),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(auth.require_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"req:{user.id}", max_requests=30, window_seconds=60)
    try:
        prefs = Preferences.model_validate(json.loads(preferences or "{}"))
    except (json.JSONDecodeError, ValidationError) as e:
        raise HTTPException(422, detail=f"invalid preferences: {e}") from e
    if len(files) > 5:
        raise HTTPException(422, detail="at most 5 files")
    req = Request(user_id=user.id, original_request=request_text.strip(), output_requirements=output_requirements, preferences=prefs.model_dump())
    db.add(req)
    db.flush()
    dest_dir = settings.upload_dir / f"user_{user.id}" / f"req_{req.id}"
    dest_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = int(settings.max_upload_mb * 1024 * 1024)
    for f in files:
        name = Path(f.filename or "upload").name
        ext = Path(name).suffix.lower()
        if ext not in settings.allowed_extensions:
            db.rollback()
            raise HTTPException(415, detail=f"unsupported file type '{ext}'; allowed: {', '.join(settings.allowed_extensions)}")
        data = await f.read(max_bytes + 1)
        if len(data) > max_bytes:
            db.rollback()
            raise HTTPException(413, detail=f"{name} exceeds {settings.max_upload_mb} MB")
        if ext == ".pdf" and not data.startswith(b"%PDF"):
            db.rollback()
            raise HTTPException(415, detail=f"{name} is not a valid PDF")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:120]
        path = dest_dir / f"{uuid.uuid4().hex[:8]}_{safe}"
        path.write_bytes(data)
        db.add(Attachment(request_id=req.id, original_name=name, stored_path=str(path), mime_kind=KIND[ext], size_bytes=len(data)))
    if sample:
        src = (settings.sample_dir / Path(sample).name)
        if not src.exists() or src.suffix.lower() not in KIND:
            db.rollback()
            raise HTTPException(404, detail="sample not found")
        path = dest_dir / src.name
        shutil.copy(src, path)
        db.add(Attachment(request_id=req.id, original_name=src.name, stored_path=str(path), mime_kind=KIND[src.suffix.lower()], size_bytes=path.stat().st_size, is_sample=True))
    db.commit()
    db.refresh(req)
    return ser.request(req)


@router.get("/requests")
def list_requests(user: User = Depends(auth.require_user), db: Session = Depends(get_db), limit: int = Query(50, le=200)):
    rows = db.scalars(select(Request).where(Request.user_id == user.id).order_by(Request.id.desc()).limit(limit)).all()
    return [ser.request(r, brief=True) | {"strategy_count": len(r.strategies), "execution_count": len(r.executions)} for r in rows]


@router.get("/requests/{rid}")
def get_request(rid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return ser.request(_user_request(db, user, rid))


@router.post("/requests/{rid}/understand")
def understand(rid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    req = _user_request(db, user, rid)
    interp = workflow.understand(db, req)
    db.commit()
    return {"request_id": req.id, "status": req.status, "interpretation": interp.model_dump()}


@router.delete("/requests")
def clear_history(user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    reqs = db.scalars(select(Request).where(Request.user_id == user.id)).all()
    if any(e.status in ("running", "paused") for r in reqs for e in r.executions):
        raise HTTPException(409, detail="cannot clear history while an execution is running")
    ex_ids = [e.id for r in reqs for e in r.executions]
    if ex_ids:
        db.execute(delete(NodePayload).where(NodePayload.execution_id.in_(ex_ids)))
    for r in reqs:
        shutil.rmtree(settings.upload_dir / f"user_{user.id}" / f"req_{r.id}", ignore_errors=True)
        shutil.rmtree(settings.upload_dir / f"req_{r.id}", ignore_errors=True)
        db.delete(r)
    db.commit()
    return {"deleted_requests": len(reqs), "deleted_executions": len(ex_ids)}


# ------------------------------------------------------------------ capabilities / providers
@router.get("/capabilities")
def capabilities(_: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    workflow.sync_registry(db)
    db.commit()
    rows = db.scalars(select(Capability).order_by(Capability.category, Capability.name)).all()
    return [{"name": c.name, "category": c.category, "description": c.description, "availability": c.availability, "input_schema": c.input_schema,
             "output_schema": c.output_schema, **(c.metadata_json or {})} for c in rows]


@router.get("/providers")
def providers(_: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    workflow.sync_registry(db)
    db.commit()
    rows = db.scalars(select(ModelProvider).order_by(ModelProvider.model_type.desc(), ModelProvider.component_id)).all()
    return [{"component_id": p.component_id, "provider": p.provider_name, "model": p.model_name, "model_type": p.model_type, "availability": p.availability,
             "availability_detail": p.availability_detail, "pricing": p.pricing_metadata, "context_limit": p.context_limit,
             "last_checked_at": ser.iso(p.last_checked_at) if p.last_checked_at else None, **(p.capability_metadata or {})} for p in rows]


@router.get("/providers/health")
def providers_health(_: User = Depends(auth.require_user)):
    comps = discover_components(check_network=True)
    return {"providers": provider_status(), "components": {"available": sum(c.availability == "available" for c in comps),
            "configured": sum(c.availability == "configured" for c in comps), "unavailable": sum(c.availability == "unavailable" for c in comps)},
            "capabilities": {c["id"]: c["availability"] for c in capability_status(comps)},
            "mode": "deterministic-demo" if not any(c.model_type == "llm" and c.availability in ("available", "configured") for c in comps) else "llm-enabled"}


@router.post("/providers/{provider}/test")
def test_provider(provider: str, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    rate_limiter.check(f"prov_test:{user.id}", max_requests=12, window_seconds=60)
    res = run_provider_check(provider)
    workflow.sync_registry(db)
    db.commit()
    return res


# ------------------------------------------------------------------ strategies
@router.post("/requests/{rid}/strategies/generate", status_code=201)
def generate(rid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    req = _user_request(db, user, rid)
    if not req.structured_interpretation:
        workflow.understand(db, req)
    interp = TaskInterpretation.model_validate(req.structured_interpretation)
    if interp.blocking_issues:
        raise HTTPException(422, detail={"message": "request cannot be planned", "blocking_issues": interp.blocking_issues})
    try:
        rows, notes, reason = workflow.generate_strategies(db, req)
    except GraphValidationError as e:
        db.rollback()
        raise HTTPException(500, detail={"message": "generated strategy failed graph validation", "problems": e.problems}) from e
    db.commit()
    return {"request_id": req.id, "strategies": [ser.strategy(s) for s in rows], "notes": notes, "recommendation": reason,
            "recommended_id": next((s.id for s in rows if s.is_recommended), None)}


@router.get("/requests/{rid}/strategies")
def list_strategies(rid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db), batch: str = Query("latest")):
    req = _user_request(db, user, rid)
    rows = sorted(req.strategies, key=lambda s: s.id)
    if batch == "latest" and rows:
        last = max(s.generation_batch for s in rows)
        rows = [s for s in rows if s.generation_batch == last]
    rec = next((s for s in rows if s.is_recommended), None)
    return {"request_id": req.id, "strategies": [ser.strategy(s) for s in rows], "recommended_id": rec.id if rec else None,
            "recommendation": (rec.comparison_metrics or {}).get("recommendation_reason") if rec else None,
            "notes": (rows[0].comparison_metrics or {}).get("generation_notes", []) if rows else []}


@router.get("/strategies/{sid}")
def get_strategy(sid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    s = _strategy(db, user, sid)
    return ser.strategy(s) | {"request": ser.request(s.request, brief=True), "executions": [ser.execution(e, with_graph=False) for e in db.scalars(select(Execution).where(Execution.strategy_id == s.id).order_by(Execution.id.desc()))]}


@router.get("/strategies/{sid}/graph")
def get_graph(sid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return ser.strategy_graph(_strategy(db, user, sid))


@router.post("/strategies/compare")
def compare(body: CompareBody, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    rows = [_strategy(db, user, i) for i in body.strategy_ids]
    if len({s.request_id for s in rows}) != 1:
        raise HTTPException(422, detail="strategies must belong to the same request")
    metrics = {s.id: s.comparison_metrics for s in rows}
    best, reason, violations = strategy_comparator.recommend(metrics, {s.id: s.name for s in rows}, (rows[0].request.structured_interpretation or {}).get("constraints", {}))
    keys = {s.id: {n.key for n in s.nodes} for s in rows}
    comps = {s.id: {f"{n.operator}:{n.component_id}" for n in s.nodes} for s in rows}
    shared = set.intersection(*comps.values()) if comps else set()
    table = [{"metric": label, **{str(s.id): fn(s.comparison_metrics) for s in rows}} for label, fn in [
        ("Proposed approach", lambda m: ((m.get("proposal") or {}).get("methodology") or "—")[:90]),
        ("Architecture", lambda m: ((m.get("proposal") or {}).get("architecture_narrative") or "—")[:90]),
        ("Execution workflow", lambda m: " → ".join(((m.get("proposal") or {}).get("workflow_steps") or [])[:4]) or "—"),
        ("Compute requirements", lambda m: (((m.get("proposal") or {}).get("projected_resources") or {}).get("compute_summary") or "Unavailable")),
        ("Quality (heuristic)", lambda m: f"{m['quality']['label']} ({m['quality']['score']})"),
        ("Estimated cost", lambda m: "Unavailable" if m["cost_usd"]["value"] is None else f"${m['cost_usd']['value']:.4f}"),
        ("Estimated latency (critical path)", lambda m: f"{m['latency_ms']['critical_path'] / 1000:.2f}s"),
        ("Tokens processed (est.)", lambda m: m["tokens"]["processed_local_count"]),
        ("LLM tokens (est.)", lambda m: m["tokens"]["llm_input"] + m["tokens"]["llm_output"]),
        ("Reliability", lambda m: m["reliability"]["label"]),
        ("Privacy", lambda m: m["privacy"]["label"]),
        ("Stages", lambda m: m["stages"]),
        ("Validation depth", lambda m: m["validation_depth"]),
        ("Complexity", lambda m: m["complexity"]),
    ]]
    return {"recommended_id": best, "recommendation": reason, "violations": {str(k): v for k, v in violations.items()}, "table": table,
            "node_differences": {str(s.id): sorted(comps[s.id] - shared) for s in rows}, "shared_operations": sorted(shared),
            "node_keys": {str(k): sorted(v) for k, v in keys.items()}}


@router.post("/strategies/{sid}/approve")
def approve(sid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    s = _strategy(db, user, sid)
    if not ((s.comparison_metrics or {}).get("proposal") or {}).get("ready"):
        raise HTTPException(409, detail="Phase 1 planning proposal is not ready for this strategy")
    spec = workflow.spec_from_db(s)
    try:
        warnings = validate_spec(spec)
    except GraphValidationError as e:
        raise HTTPException(409, detail={"message": "strategy failed validation and cannot be approved", "problems": e.problems}) from e
    s.approved_at = utcnow()
    s.request.status = "approved"
    db.commit()
    return {"strategy_id": s.id, "approved_at": ser.iso(s.approved_at), "checks": ["graph is acyclic", "single entry node and final output sink",
            "all input contracts satisfied by upstream outputs", "all components usable or have usable fallbacks"], "warnings": warnings}


class ReviseBody(BaseModel):
    proposed_solution_markdown: str | None = None
    objective: str | None = None


@router.post("/strategies/{sid}/revise")
def revise_strategy(sid: int, body: ReviseBody, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    """Update proposal details and reset approval so the user must re-approve before execution."""
    s = _strategy(db, user, sid)
    metrics = dict(s.comparison_metrics or {})
    prop = dict(metrics.get("proposal") or {})
    if body.proposed_solution_markdown is not None:
        prop["proposed_solution_markdown"] = body.proposed_solution_markdown
    if body.objective is not None:
        s.objective = body.objective
        prop.setdefault("input_understanding", {})["primary_objective"] = body.objective
    metrics["proposal"] = prop
    s.comparison_metrics = metrics
    s.approved_at = None
    s.request.status = "strategies_ready"
    db.commit()
    return ser.strategy(s)


# ------------------------------------------------------------------ executions
@router.post("/executions", status_code=201)
async def create_execution(body: ExecutionCreate, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    rate_limiter.check(f"exec:{user.id}", max_requests=20, window_seconds=60)
    s = _strategy(db, user, body.strategy_id)
    if not s.approved_at:
        raise HTTPException(409, detail="strategy must be explicitly approved before execution")
    try:
        validate_spec(workflow.spec_from_db(s))
    except GraphValidationError as e:
        raise HTTPException(409, detail={"message": "strategy no longer valid", "problems": e.problems}) from e
    if any(e.status in ("running", "paused") for e in db.scalars(select(Execution).where(Execution.request_id == s.request_id))):
        raise HTTPException(409, detail="an execution for this request is already running")
    ex = engine.prepare_execution(db, s, body.test_faults)
    s.request.status = "executing"
    db.commit()
    engine.start_background(ex.id)
    return ser.execution(ex)


@router.get("/executions")
def list_executions(user: User = Depends(auth.require_user), db: Session = Depends(get_db), status: str | None = None, limit: int = Query(100, le=500)):
    q = select(Execution).join(Request).where(Request.user_id == user.id).order_by(Execution.id.desc()).limit(limit)
    if status:
        q = q.where(Execution.status == status)
    out = []
    for e in db.scalars(q):
        tel = db.scalars(select(Telemetry).where(Telemetry.execution_id == e.id)).all()
        out.append(ser.execution(e, with_graph=False) | {"tokens": sum((t.input_tokens or 0) + (t.output_tokens or 0) for t in tel),
                   "replans": db.query(ReplanningEvent).filter(ReplanningEvent.execution_id == e.id).count()})
    return out


@router.get("/executions/{eid}")
def get_execution(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    ex = _execution(db, user, eid)
    tel = db.scalars(select(Telemetry).where(Telemetry.execution_id == ex.id)).all()
    d = ser.execution(ex)
    d["telemetry"] = {"tokens_in": sum(t.input_tokens or 0 for t in tel), "tokens_out": sum(t.output_tokens or 0 for t in tel),
                      "llm_tokens": sum((t.input_tokens or 0) + (t.output_tokens or 0) for t in tel if t.token_source == "provider_reported"),
                      "actual_cost": None if any(t.cost_basis.startswith("unknown") for t in tel) else round(sum(t.actual_cost or 0 for t in tel), 6),
                      "estimated_cost": (ex.strategy.comparison_metrics or {}).get("cost_usd", {}).get("value"),
                      "estimated_latency_ms": (ex.strategy.comparison_metrics or {}).get("latency_ms", {}).get("critical_path"),
                      "node_calls": len(tel), "failed_calls": sum(1 for t in tel if not t.success)}
    d["replans"] = [{"id": r.id, "action": r.action, "original": r.original_node_id, "replacement": r.replacement_node_id, "reason": r.reason,
                     "details": r.details, "timestamp": ser.iso(r.timestamp)} for r in db.scalars(select(ReplanningEvent).where(ReplanningEvent.execution_id == ex.id))]
    d["validations"] = [{"node": v.node_id, "type": v.validation_type, "result": v.result, "score": v.score, "explanation": v.explanation}
                        for v in db.scalars(select(ValidationResult).where(ValidationResult.execution_id == ex.id))]
    return d


def _event(e: ExecutionEvent) -> dict:
    return {"id": e.id, "type": e.event_type, "node": e.node_id, "data": e.event_data, "timestamp": ser.iso(e.timestamp)}


@router.get("/executions/{eid}/events")
def events(eid: int, after: int = 0, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    _execution(db, user, eid)
    return [_event(e) for e in db.scalars(select(ExecutionEvent).where(ExecutionEvent.execution_id == eid, ExecutionEvent.id > after).order_by(ExecutionEvent.id))]


@router.get("/executions/{eid}/stream")
async def stream(eid: int, after: int = 0, user: User = Depends(auth.require_user)):
    """Server-Sent Events: replays persisted events, then tails new ones until the execution is terminal."""
    with SessionLocal() as db:
        _execution(db, user, eid)

    async def gen():
        last = after
        idle = 0
        while True:
            with SessionLocal() as db:
                rows = db.scalars(select(ExecutionEvent).where(ExecutionEvent.execution_id == eid, ExecutionEvent.id > last).order_by(ExecutionEvent.id)).all()
                status = db.get(Execution, eid).status
            for r in rows:
                last = r.id
                yield f"id: {r.id}\nevent: message\ndata: {json.dumps(_event(r))}\n\n"
            if status in TERMINAL_EXEC and not rows:
                yield f"event: end\ndata: {json.dumps({'status': status})}\n\n"
                return
            idle = 0 if rows else idle + 1
            if idle and idle % 40 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(0.15)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _control(db: Session, user: User, eid: int, value: str, allowed_from: set[str]) -> dict:
    ex = _execution(db, user, eid)
    if ex.status not in allowed_from:
        raise HTTPException(409, detail=f"cannot {value} an execution in status '{ex.status}'")
    ex.control = value
    db.commit()
    return {"execution_id": ex.id, "control": value, "note": "takes effect at the next node boundary; running nodes complete"}


@router.post("/executions/{eid}/cancel")
def cancel(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return _control(db, user, eid, "cancel", {"running", "paused", "created"})


@router.post("/executions/{eid}/pause")
def pause(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return _control(db, user, eid, "pause", {"running"})


@router.post("/executions/{eid}/resume")
def resume(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return _control(db, user, eid, "run", {"paused", "running"})


@router.get("/executions/{eid}/result")
def result(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    ex = _execution(db, user, eid)
    if ex.status not in TERMINAL_EXEC:
        raise HTTPException(409, detail="execution has not finished")
    payload = db.get(NodePayload, ex.final_output_reference) if ex.final_output_reference else None
    return {"execution_id": ex.id, "status": ex.status, "confidence_state": ex.confidence_state, "result": (payload.data or {}).get("result") if payload else None,
            "error_message": ex.error_message, "explain": explain_execution(db, ex)}


@router.get("/executions/{eid}/result/download")
def download(eid: int, fmt: str = Query("md", pattern="^(md|json)$"), user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    ex = _execution(db, user, eid)
    payload = db.get(NodePayload, ex.final_output_reference) if ex.final_output_reference else None
    if not payload:
        raise HTTPException(404, detail="no final result")
    res = payload.data["result"]
    if fmt == "json":
        body, mt = json.dumps(res["json"], indent=2, default=str), "application/json"
    else:
        body, mt = res["markdown"], "text/markdown"
    return PlainTextResponse(body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="neuroroute-execution-{eid}.{fmt}"'})


@router.get("/executions/{eid}/trace")
def trace(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    ex = _execution(db, user, eid)
    sensitive = (ex.request.preferences or {}).get("privacy") in ("sensitive", "local_only")
    tel = {}
    for t in db.scalars(select(Telemetry).where(Telemetry.execution_id == eid).order_by(Telemetry.id)):
        tel.setdefault(t.node_id, []).append({"attempt": t.attempt, "duration_ms": t.duration, "model": t.model, "provider": t.provider, "mode": t.processing_mode,
                                              "input_tokens": t.input_tokens, "output_tokens": t.output_tokens, "token_source": t.token_source,
                                              "estimated_cost": t.estimated_cost, "actual_cost": t.actual_cost, "cost_basis": t.cost_basis, "success": t.success})
    vals = {}
    for v in db.scalars(select(ValidationResult).where(ValidationResult.execution_id == eid)):
        vals[v.node_id] = {"type": v.validation_type, "result": v.result, "score": v.score, "explanation": v.explanation, "details": v.details}
    nodes = []
    for n in db.scalars(select(ExecutionNode).where(ExecutionNode.execution_id == eid).order_by(ExecutionNode.started_at.is_(None), ExecutionNode.started_at, ExecutionNode.id)):
        d = ser.exec_node(n)
        d["telemetry"] = tel.get(n.key, [])
        d["validation"] = vals.get(n.key)
        if sensitive:
            d["input_summary"] = "[redacted: sensitive request]"
        nodes.append(d)
    return {"execution_id": eid, "redacted": sensitive, "nodes": nodes}


@router.get("/executions/{eid}/nodes/{key}/output")
def node_output(eid: int, key: str, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    ex = _execution(db, user, eid)
    if (ex.request.preferences or {}).get("privacy") in ("sensitive", "local_only"):
        raise HTTPException(403, detail="intermediate outputs are hidden for sensitive requests")
    n = db.scalar(select(ExecutionNode).where(ExecutionNode.execution_id == eid, ExecutionNode.key == key))
    if not n or not n.output_reference:
        _404("node output")
    data = db.get(NodePayload, n.output_reference).data
    text = json.dumps(data, default=str)
    if len(text) > 60000:  # keep inspector responsive (e.g. TF-IDF vocabularies)
        data = {k: (v if len(json.dumps(v, default=str)) < 12000 else f"<{type(v).__name__} truncated, {len(json.dumps(v, default=str))} bytes>") for k, v in data.items()}
    return {"key": key, "output": data}


@router.get("/executions/{eid}/explain")
def explain(eid: int, user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return explain_execution(db, _execution(db, user, eid))


# ------------------------------------------------------------------ analytics
def _filters(date_from: str | None = None, date_to: str | None = None, strategy: str | None = None, model: str | None = None, status: str | None = None) -> dict:
    def p(s):
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace("Z", ""))
        except ValueError as e:
            raise HTTPException(422, detail=f"invalid date: {s}") from e
    return {"date_from": p(date_from), "date_to": p(date_to), "strategy_type": strategy or None, "model": model or None, "status": status or None}


@router.get("/analytics/overview")
def a_overview(f: dict = Depends(_filters), user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return analytics.overview(db, user_id=user.id, **f)


@router.get("/analytics/telemetry")
def a_telemetry(f: dict = Depends(_filters), user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return analytics.telemetry_series(db, user_id=user.id, **f)


@router.get("/analytics/models")
def a_models(f: dict = Depends(_filters), user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return analytics.model_stats(db, user_id=user.id, **f)


@router.get("/analytics/strategies")
def a_strategies(f: dict = Depends(_filters), user: User = Depends(auth.require_user), db: Session = Depends(get_db)):
    return analytics.strategy_stats(db, user_id=user.id, **f)


@router.get("/settings")
def get_settings(_: User = Depends(auth.require_user)):
    return {"max_upload_mb": settings.max_upload_mb, "allowed_extensions": list(settings.allowed_extensions), "node_timeout_s": settings.node_timeout_s,
            "max_parallel_nodes": settings.max_parallel_nodes, "providers": provider_status(),
            "database": settings.database_url.split("///")[-1] if settings.database_url.startswith("sqlite") else "configured",
            "components": len(components())}
