from __future__ import annotations

from app.models.entities import Attachment, Execution, ExecutionEdge, ExecutionNode, Request, Strategy
from app.services.capabilities.catalog import component


def iso(d):
    return d.isoformat() + "Z" if d else None


def attachment(a: Attachment) -> dict:
    return {"id": a.id, "name": a.original_name, "kind": a.mime_kind, "size_bytes": a.size_bytes, "is_sample": a.is_sample}


def request(r: Request, brief: bool = False) -> dict:
    d = {"id": r.id, "original_request": r.original_request, "status": r.status, "created_at": iso(r.created_at),
         "attachments": [attachment(a) for a in r.attachments], "preferences": r.preferences, "output_requirements": r.output_requirements}
    if not brief:
        d["structured_interpretation"] = r.structured_interpretation
        d["strategy_count"] = len(r.strategies)
        d["execution_ids"] = [e.id for e in r.executions]
    return d


def _comp(cid: str) -> dict:
    c = component(cid)
    return {"id": cid, "model_type": c.model_type if c else "unknown", "provider": c.provider if c else "unknown", "model_name": c.model_name if c else cid,
            "privacy": c.privacy if c else None, "availability": c.availability if c else "unknown"}


def strategy(s: Strategy, with_graph: bool = True) -> dict:
    d = {"id": s.id, "request_id": s.request_id, "batch": s.generation_batch, "name": s.name, "description": s.description, "strategy_type": s.strategy_type,
         "objective": s.objective, "metrics": s.comparison_metrics, "proposal": (s.comparison_metrics or {}).get("proposal"), "policy": s.policy,
         "is_recommended": s.is_recommended, "approved_at": iso(s.approved_at), "created_at": iso(s.created_at)}
    if with_graph:
        d["graph"] = strategy_graph(s)
    return d


def strategy_graph(s: Strategy) -> dict:
    keys = {n.id: n.key for n in s.nodes}
    est = (s.comparison_metrics or {}).get("nodes", {})
    return {
        "nodes": [{"key": n.key, "id": n.id, "node_type": n.node_type, "name": n.node_name, "operator": n.operator, "component": _comp(n.component_id),
                   "description": n.description, "config": {k: v for k, v in (n.configuration or {}).items() if not k.startswith("_")},
                   "inputs": (n.input_schema or {}).get("required", []), "outputs": (n.output_schema or {}).get("produces", []),
                   "estimate": est.get(n.key), "order": n.order_index} for n in s.nodes],
        "edges": [{"id": e.id, "source": keys[e.source_node_id], "target": keys[e.target_node_id], "dependency_type": e.dependency_type, "condition": e.condition} for e in s.edges],
    }


def exec_node(n: ExecutionNode) -> dict:
    return {"key": n.key, "id": n.id, "node_type": n.node_type, "name": n.node_name, "operator": n.operator, "component": _comp(n.component_id),
            "status": n.status, "attempts": n.attempts, "added_by_replan": n.added_by_replan, "started_at": iso(n.started_at), "completed_at": iso(n.completed_at),
            "duration_ms": n.duration_ms, "input_summary": n.input_summary, "output_summary": n.output_summary, "error_message": n.error_message,
            "processing_mode": n.processing_mode, "config": {k: v for k, v in (n.configuration or {}).items() if not k.startswith("_")},
            "has_output": n.output_reference is not None}


def exec_edge(e: ExecutionEdge) -> dict:
    return {"id": e.id, "source": e.source_key, "target": e.target_key, "dependency_type": e.dependency_type, "condition": e.condition,
            "active": e.active, "added_by_replan": e.added_by_replan, "removed_by_replan": e.removed_by_replan}


def execution(ex: Execution, with_graph: bool = True) -> dict:
    d = {"id": ex.id, "request_id": ex.request_id, "strategy_id": ex.strategy_id, "strategy_name": ex.strategy.name, "strategy_type": ex.strategy.strategy_type,
         "status": ex.status, "control": ex.control, "test_faults": ex.test_faults, "started_at": iso(ex.started_at), "completed_at": iso(ex.completed_at),
         "total_duration_ms": ex.total_duration, "confidence_state": ex.confidence_state, "error_message": ex.error_message, "created_at": iso(ex.created_at),
         "request_text": ex.request.original_request}
    if with_graph:
        d["nodes"] = [exec_node(n) for n in ex.nodes]
        d["edges"] = [exec_edge(e) for e in ex.edges]
    return d
