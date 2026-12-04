"""Persistence-aware coordination of the request → understanding → strategies flow."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.entities import Capability, ModelProvider, Request, Strategy, StrategyEdge, StrategyNode, User
from app.schemas.core import Preferences, StrategySpec, TaskInterpretation
from app.services.capabilities.catalog import CAPABILITIES, capability_status, components
from app.services.intelligence import request_understanding, strategy_comparator, strategy_generator
from app.services.orchestration.graph import validate_spec

DEFAULT_USER_EMAIL = "local@neuroroute.dev"


def default_user(db: Session) -> User:
    u = db.scalar(select(User).where(User.email == DEFAULT_USER_EMAIL))
    if not u:
        u = User(name="Local User", email=DEFAULT_USER_EMAIL)
        db.add(u)
        db.flush()
    return u


def sync_registry(db: Session) -> None:
    """Mirror the discovered component/capability registry into the database."""
    comps = components(refresh=True)
    existing = {p.component_id: p for p in db.scalars(select(ModelProvider))}
    for c in comps:
        row = existing.get(c.id) or ModelProvider(component_id=c.id)
        row.provider_name, row.model_name, row.model_type = c.provider, c.model_name, c.model_type
        row.availability, row.availability_detail = c.availability, c.availability_detail
        row.context_limit = c.context_limit
        if c.last_checked_at:
            from datetime import datetime
            try:
                row.last_checked_at = datetime.fromisoformat(c.last_checked_at.replace("Z", ""))
            except ValueError:
                pass
        row.pricing_metadata = {"input_per_mtok_usd": c.price_in_per_mtok, "output_per_mtok_usd": c.price_out_per_mtok,
                                "pricing_tier": c.pricing_tier,
                                "basis": "local compute" if c.model_type == "deterministic" else ("configured" if c.price_in_per_mtok is not None else c.pricing_tier)}
        row.capability_metadata = {"capabilities": c.capabilities, "operators": c.operators, "privacy": c.privacy, "quality_tier": c.quality_tier,
                                   "latency_default": {"base_ms": c.base_ms, "ms_per_1k_tokens": c.ms_per_1k_tokens}, "description": c.description}
        db.add(row)
    for old_id, row in existing.items():
        if old_id not in {c.id for c in comps}:
            row.availability, row.availability_detail = "not_configured", "no longer configured in environment"
    db.flush()
    status = {s["id"]: s for s in capability_status(comps)}
    caps = {c.name: c for c in db.scalars(select(Capability))}
    for cd in CAPABILITIES:
        row = caps.get(cd.id) or Capability(name=cd.id)
        st = status[cd.id]
        row.category, row.description = cd.category, cd.description
        row.input_schema, row.output_schema = {"types": cd.input_types}, {"types": cd.output_types}
        row.availability = st["availability"]
        first = st["usable_components"][0] if st["usable_components"] else None
        row.provider_id = db.scalar(select(ModelProvider.id).where(ModelProvider.component_id == first)) if first else None
        row.metadata_json = {"components": st["components"], "usable_components": st["usable_components"], "note": st["note"], "constraints": cd.constraints}
        db.add(row)


def understand(db: Session, req: Request) -> TaskInterpretation:
    prefs = Preferences.model_validate(req.preferences or {})
    atts = [{"id": a.id, "name": a.original_name, "kind": a.mime_kind, "path": a.stored_path, "size_bytes": a.size_bytes, "is_sample": a.is_sample} for a in req.attachments]
    interp = request_understanding.understand(req.original_request, atts, prefs, req.output_requirements)
    req.structured_interpretation = interp.model_dump()
    req.status = "blocked" if interp.blocking_issues else "understood"
    return interp


def persist_strategy(db: Session, req: Request, spec: StrategySpec, metrics: dict, batch: int) -> Strategy:
    s = Strategy(request_id=req.id, generation_batch=batch, name=spec.name, description=spec.description, strategy_type=spec.strategy_type,
                 objective=spec.objective, comparison_metrics=metrics, policy=spec.policy)
    db.add(s)
    db.flush()
    ids = {}
    for i, n in enumerate(spec.nodes):
        cfg = dict(n.config)
        cfg["rationale"] = n.rationale
        row = StrategyNode(strategy_id=s.id, key=n.key, node_type=n.node_type, node_name=n.name, operator=n.operator, component_id=n.component_id,
                           description=n.description, configuration=cfg, input_schema={"required": n.inputs}, output_schema={"produces": n.outputs}, order_index=i)
        db.add(row)
        db.flush()
        ids[n.key] = row.id
    for e in spec.edges:
        db.add(StrategyEdge(strategy_id=s.id, source_node_id=ids[e.source], target_node_id=ids[e.target], dependency_type=e.dependency_type, condition=e.condition))
    db.flush()
    return s


def spec_from_db(s: Strategy) -> StrategySpec:
    keys = {n.id: n.key for n in s.nodes}
    return StrategySpec(
        name=s.name, strategy_type=s.strategy_type, description=s.description, objective=s.objective, policy=s.policy or {},
        nodes=[{"key": n.key, "node_type": n.node_type, "name": n.node_name, "operator": n.operator, "component_id": n.component_id, "description": n.description,
                "rationale": (n.configuration or {}).get("rationale", ""), "config": n.configuration or {}, "inputs": (n.input_schema or {}).get("required", []),
                "outputs": (n.output_schema or {}).get("produces", [])} for n in s.nodes],
        edges=[{"source": keys[e.source_node_id], "target": keys[e.target_node_id], "dependency_type": e.dependency_type, "condition": e.condition} for e in s.edges],
    )


def generate_strategies(db: Session, req: Request) -> tuple[list[Strategy], list[str], str]:
    interp = TaskInterpretation.model_validate(req.structured_interpretation)
    specs, notes = strategy_generator.generate(interp)
    calib = strategy_comparator.calibration_from_history(db, user_id=req.user_id)
    batch = (db.scalar(select(func.max(Strategy.generation_batch)).where(Strategy.request_id == req.id)) or 0) + 1
    rows, metrics = [], {}
    for spec in specs:
        warnings = validate_spec(spec)  # raises on invalid graphs — never persist an invalid strategy
        m = strategy_comparator.estimate(spec, interp, calib)
        m["graph_warnings"] = warnings
        row = persist_strategy(db, req, spec, m, batch)
        rows.append(row)
        metrics[row.id] = m
    best, reason, violations = strategy_comparator.recommend(metrics, {r.id: r.name for r in rows}, interp.constraints)
    from app.services.intelligence.universal_solution import build_phase1_proposal

    all_summary = [
        {
            "id": r.id,
            "name": r.name,
            "strategy_type": r.strategy_type,
            "quality_score": (metrics[r.id].get("quality") or {}).get("score"),
            "estimated_latency_ms": (metrics[r.id].get("latency_ms") or {}).get("critical_path"),
            "estimated_cost_usd": (metrics[r.id].get("cost_usd") or {}).get("value"),
        }
        for r in rows
    ]
    # Phase 1: Generate the complete proposed solution, architecture, workflow, projected resources,
    # and planning consumption BEFORE Execute is ever clicked.
    primary_spec = next((sp for r, sp in zip(rows, specs) if r.id == best), specs[0])
    primary_proposal = build_phase1_proposal(req.original_request, interp.model_dump(), primary_spec, all_summary, reason)

    for r, sp in zip(rows, specs):
        m = dict(r.comparison_metrics)
        m["constraint_violations"] = violations.get(r.id, [])
        m["generation_notes"] = notes
        if r.id == best:
            r.is_recommended = True
            m["recommendation_reason"] = reason
            m["proposal"] = primary_proposal
        else:
            # Share the Phase-1 LLM proposal & planning consumption while tailoring the strategy's own execution graph & tech table
            from app.services.intelligence.universal_solution import _strategy_spec_mermaid

            m["proposal"] = {
                **primary_proposal,
                "execution_graph_mermaid": _strategy_spec_mermaid(sp),
                "technologies": [
                    {"node": n.name, "operator": n.operator, "component": n.component_id, "rationale": n.rationale}
                    for n in sp.nodes
                ],
            }
        r.comparison_metrics = m
    req.status = "strategies_ready"
    return rows, notes, reason
