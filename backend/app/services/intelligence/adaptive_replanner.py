"""Adaptive replanner.

Produces graph modifications in response to (a) node failures after retries
and (b) failed validations. Every modification is a new node/edge — originals
are kept and marked superseded — so the original strategy and the full history
are preserved. Recovery happens only when a valid alternative path exists and
the approved strategy's policy permits it (max_replans).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.services.capabilities.catalog import component, usable
from app.services.orchestration.graph import ancestors, descendants
from app.services.orchestration.runtime import REdge, RNode, RuntimeGraph


@dataclass
class RecoveryPlan:
    action: str
    reason: str
    original: str
    replacement: str | None
    new_nodes: list[RNode] = field(default_factory=list)
    new_edges: list[REdge] = field(default_factory=list)
    removed_edges: list[REdge] = field(default_factory=list)
    superseded: dict[str, str] = field(default_factory=dict)
    details: dict = field(default_factory=dict)


def _copy(node: RNode, suffix: str, order: int, **changes) -> RNode:
    cfg = dict(node.config)
    cfg.update(changes.pop("config", {}))
    return RNode(key=f"{node.key}{suffix}", node_type=node.node_type, name=changes.pop("name", f"{node.name} (replan)"), operator=node.operator,
                 component_id=changes.pop("component_id", node.component_id), original_component_id=changes.pop("component_id_orig", node.original_component_id),
                 config=cfg, inputs_decl=node.inputs_decl, outputs_decl=node.outputs_decl, order=order, added_by_replan=True)


def plan_node_replacement(g: RuntimeGraph, key: str, error: str) -> RecoveryPlan | None:
    node = g.nodes[key]
    tried = set(node.tried) | {node.component_id}
    options = [f for f in node.config.get("fallbacks", []) if f not in tried and usable(component(f)) and node.operator in (component(f).operators if component(f) else [])]
    if not options:
        return None
    alt = options[0]
    n = sum(1 for k in g.nodes if k.startswith(f"{node.key}__alt")) + 1
    new = _copy(node, f"__alt{n}", g.next_order(), component_id=alt, name=f"{node.name} · {component(alt).model_name}",
                config={"fallbacks": [f for f in node.config.get("fallbacks", []) if f != alt]})
    new.tried = sorted(tried)
    new.original_component_id = node.original_component_id
    plan = RecoveryPlan("node_replacement", f"{node.name} failed after {node.attempts} attempt(s) ({error[:160]}). "
                        f"Replacing component {node.component_id} with alternative {alt}.", key, new.key, details={"alternative": alt, "error": error[:300]})
    plan.new_nodes.append(new)
    for e in g.in_edges(key):
        plan.new_edges.append(REdge(e.source, new.key, e.dependency_type, e.condition, e.active, added_by_replan=True))
    for e in g.out_edges(key):
        plan.removed_edges.append(e)
        plan.new_edges.append(REdge(new.key, e.target, e.dependency_type, e.condition, e.active, added_by_replan=True))
    plan.superseded[key] = new.key
    return plan


def plan_validation_recovery(g: RuntimeGraph, vkey: str, validation: dict) -> RecoveryPlan | None:
    vnode = g.nodes[vkey]
    round_ = int(vnode.config.get("replan_round", 0))
    max_replans = int(vnode.config.get("max_replans", 0))
    kind = validation.get("failure_kind")
    if round_ >= max_replans:
        return None
    prev = vnode.config.get("prev_score")
    if prev is not None and float(validation.get("score", 0)) <= float(prev):
        return None  # the previous recovery did not improve the score; further identical recovery is not justified
    pairs = g.pairs(active_only=True)
    anc = ancestors(vkey, pairs)
    missing = (validation.get("details") or {}).get("missing_aspects") or []
    analyzers = [k for k in anc if g.nodes[k].operator == "analyze_aspects" and g.nodes[k].status == "completed" and not g.nodes[k].superseded_by
                 and g.nodes[k].config.get("output_key", "findings") == "findings"]
    retrievers = [k for k in anc if g.nodes[k].operator == "retrieve_evidence" and not g.nodes[k].superseded_by and k in set().union(*(ancestors(a, pairs) for a in analyzers) or [set()])]

    if kind in ("insufficient_coverage", "unsupported_claims", "malformed_output") and retrievers:
        targets = [r for r in retrievers if not missing or set(g.nodes[r].config.get("aspects", [])) & set(missing)] or retrievers
        action = "additional_retrieval"
        reason = (f"{vnode.name} failed ({validation.get('explanation', '')}) "
                  + (f"Missing aspects: {', '.join(missing)}. " if missing else "")
                  + "Recovery: re-run retrieval with doubled depth and hybrid ranking, targeted query expansion for the weak aspects, "
                  "then re-execute the affected analysis and validation nodes.")
    elif kind in ("unsupported_claims", "malformed_output") and analyzers:
        targets, action = [], "alternative_model"
        reason = f"{vnode.name} failed ({validation.get('explanation', '')}). Recovery: re-run analysis with an alternative component."
    else:
        return None

    chain: set[str] = set()
    for r in targets:
        chain |= (descendants(r, pairs) & anc) | {r}
    if action == "alternative_model":
        for a in analyzers:
            chain |= (descendants(a, pairs) & anc) | {a}
    chain.add(vkey)
    # affected downstream nodes that already ran (or are running) are re-executed too
    for k in list(chain):
        for d in descendants(k, pairs):
            if d not in chain and g.nodes[d].status in ("completed", "running") and g.nodes[d].node_type != "final_output":
                chain.add(d)
    ordered = [k for k in g.ordered_keys() if k in chain]
    suffix = f"__r{round_ + 1}"
    order = g.next_order()
    plan = RecoveryPlan(action, reason, vkey, f"{vkey}{suffix}", details={"missing_aspects": missing, "failure_kind": kind, "round": round_ + 1, "rerun": ordered})
    mapping = {}
    for k in ordered:
        n = g.nodes[k]
        changes: dict = {"config": {}}
        if n.operator == "retrieve_evidence" and k in targets:
            changes["config"] = {"top_k": int(n.config.get("top_k", 5)) * 2, "method": "hybrid", "prefilter": False,
                                 "extra_query": {a: "however limitation limited only not fails future concern weakness" if a == "limitations" else "propose introduce novel present show"
                                                 for a in (missing or n.config.get("aspects", []))}}
            changes["component_id"] = "local/hybrid-retriever"
            changes["name"] = f"{n.name} · expanded"
        elif n.operator == "analyze_aspects" and action == "alternative_model":
            alts = [f for f in n.config.get("fallbacks", []) if f != n.component_id and usable(component(f))]
            if not alts:
                return None
            changes["component_id"] = alts[0]
            changes["name"] = f"{n.name} · {component(alts[0]).model_name}"
        if k == vkey:
            changes["config"]["replan_round"] = round_ + 1
            changes["config"]["prev_score"] = float(validation.get("score", 0))
        if n.operator == "validate_agreement":
            changes["config"] = {**changes["config"], "primary": mapping.get(n.config.get("primary"), n.config.get("primary"))}
        new = _copy(n, suffix, order, **changes)
        order += 1
        mapping[k] = new.key
        plan.new_nodes.append(new)
        plan.superseded[k] = new.key
    for k in ordered:
        for e in g.in_edges(k):
            plan.new_edges.append(REdge(mapping.get(e.source, e.source), mapping[k], e.dependency_type, e.condition, e.active, added_by_replan=True))
        for e in g.out_edges(k):
            if e.target in chain:
                continue
            plan.removed_edges.append(e)
            plan.new_edges.append(REdge(mapping[k], e.target, e.dependency_type, e.condition, e.active, added_by_replan=True))
    return plan
