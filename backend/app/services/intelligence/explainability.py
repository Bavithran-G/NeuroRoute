"""Explainability: answers built from persisted records, not generated prose."""
from __future__ import annotations

from sqlalchemy import select

from app.models.entities import Execution, ExecutionNode, ReplanningEvent, Strategy, ValidationResult
from app.services.capabilities.catalog import component


def explain_execution(db, ex: Execution) -> dict:
    strat: Strategy = ex.strategy
    siblings = db.scalars(select(Strategy).where(Strategy.request_id == ex.request_id, Strategy.generation_batch == strat.generation_batch)).all()
    rec = next((s for s in siblings if s.is_recommended), None)
    nodes = db.scalars(select(ExecutionNode).where(ExecutionNode.execution_id == ex.id).order_by(ExecutionNode.id)).all()
    replans = db.scalars(select(ReplanningEvent).where(ReplanningEvent.execution_id == ex.id).order_by(ReplanningEvent.id)).all()
    vals = db.scalars(select(ValidationResult).where(ValidationResult.execution_id == ex.id).order_by(ValidationResult.id)).all()
    interp = ex.request.structured_interpretation or {}

    why_strategy = [f"You approved '{strat.name}'."]
    if rec and rec.id == strat.id:
        why_strategy.append("It was the recommended strategy: " + (strat.comparison_metrics or {}).get("recommendation_reason", ""))
    elif rec:
        why_strategy.append(f"The recommendation was '{rec.name}'; you chose a different trade-off, which NeuroRoute respects.")
    why_strategy.append(strat.description)

    why_models = []
    for n in nodes:
        comp = component(n.component_id)
        reason = (n.configuration or {}).get("selection_reason", "added by replanning")
        why_models.append({"node": n.key, "name": n.node_name, "component": n.component_id,
                           "kind": comp.model_type if comp else "?", "reason": reason, "replanned": n.added_by_replan})

    why_ops = [{"node": n.key, "name": n.node_name, "rationale": (n.configuration or {}).get("rationale") or (n.configuration or {}).get("selection_reason", "")}
               for n in nodes if not n.added_by_replan]
    failures = [{"node": n.key, "name": n.node_name, "error": n.error_message, "status": n.status} for n in nodes if n.status in ("failed", "blocked")]
    why_replan = [{"action": r.action, "original": r.original_node_id, "replacement": r.replacement_node_id, "reason": r.reason,
                   "new_nodes": (r.details or {}).get("new_nodes", [])} for r in replans]

    limitations = []
    llm_used = any((n.processing_mode == "llm") for n in nodes)
    if not llm_used:
        limitations.append("No language model was used: findings are extracted source sentences chosen by cue lexicons and lexical retrieval. "
                           "They can miss paraphrased or implicit points and do not constitute generated reasoning.")
    for u in interp.get("unavailable_capabilities", []):
        limitations.append(f"{u['capability']} unavailable — {u['impact']}")
    failed_vals = [v for v in vals if v.result == "failed"]
    if failed_vals and ex.status == "completed_with_warnings":
        limitations.append("At least one validation failed without a permitted recovery; review flagged findings.")
    if any(n.component_id == "local/tfidf-embedder" for n in nodes):
        limitations.append("Embeddings are lexical TF-IDF vectors, so retrieval matches vocabulary, not meaning.")
    limitations.append("Quality, reliability and latency estimates shown before execution are heuristics; durations and token counts after execution are measured.")

    return {"why_strategy": " ".join(why_strategy), "why_models": why_models, "why_operations": why_ops, "why_failures": failures,
            "why_replanning": why_replan, "limitations": limitations,
            "validation": [{"node": v.node_id, "type": v.validation_type, "result": v.result, "score": v.score, "explanation": v.explanation} for v in vals]}
