"""Resource estimation and strategy comparison.

Every metric is derived from the strategy graph and component metadata, and
labelled with its basis:
* tokens: local token count of the inputs, propagated through node rules;
* latency: per-component calibration from persisted telemetry when available,
  otherwise the component's default calibration constants; critical path for
  parallel graphs;
* cost: configured provider pricing x estimated tokens; local components cost
  0; unknown pricing yields `None` (never guessed);
* quality / reliability: structural heuristics (documented below), not
  measured accuracy.
"""
from __future__ import annotations

from collections import defaultdict

from app.schemas.core import StrategySpec, TaskInterpretation
from app.services.capabilities.catalog import component


def calibration_from_history(db, user_id: int | None = None) -> dict[str, dict]:
    """ms per 1k tokens per component learned from persisted telemetry (measured)."""
    if db is None:
        return {}
    from sqlalchemy import func, select

    from app.models.entities import Execution, Request, Telemetry

    q = (
        select(Telemetry.model, func.avg(Telemetry.duration), func.avg(Telemetry.input_tokens), func.count())
        .join(Execution, Telemetry.execution_id == Execution.id)
        .join(Request, Execution.request_id == Request.id)
        .where(Telemetry.success.is_(True))
    )
    if user_id is not None:
        q = q.where(Request.user_id == user_id)
    rows = db.execute(q.group_by(Telemetry.model)).all()
    out = {}
    for model, avg_ms, avg_tok, n in rows:
        if n >= 2 and avg_tok:
            out[model] = {"ms_per_1k": float(avg_ms) / max(float(avg_tok) / 1000, 0.05), "avg_ms": float(avg_ms), "samples": int(n)}
    # orchestration overhead per node (scheduling, persistence, events), measured from finished executions
    ex_q = (
        select(Execution.id, Execution.total_duration)
        .join(Request, Execution.request_id == Request.id)
        .where(Execution.total_duration.is_not(None), Execution.status.like("completed%"))
    )
    if user_id is not None:
        ex_q = ex_q.where(Request.user_id == user_id)
    exs = db.execute(ex_q.order_by(Execution.id.desc()).limit(30)).all()
    per_node = []
    for eid, total in exs:
        r = db.execute(select(func.sum(Telemetry.duration), func.count(func.distinct(Telemetry.node_id))).where(Telemetry.execution_id == eid)).one()
        if r[1]:
            per_node.append(max(0.0, (float(total) - float(r[0] or 0)) / r[1]))
    if per_node:
        out["_overhead"] = {"ms_per_node": sum(per_node) / len(per_node), "samples": len(per_node)}
    return out


def _node_tokens(node, T: int, chunk_words: int, top_k: int) -> tuple[int, int]:
    """(input_tokens, output_tokens) estimate for a node given document tokens T."""
    op = node.operator
    n_aspects = max(1, len(node.config.get("aspects", [])))
    if op in ("extract_text", "segment_sections", "chunk_text", "embed_chunks", "classify_sentences", "load_dataset", "profile_data",
              "analyze_trends", "detect_anomalies", "analyze_correlations", "validate_statistics"):
        return T, T if op in ("extract_text", "chunk_text") else 0
    if op == "retrieve_evidence":
        return T, min(T, node.config.get("top_k", top_k) * n_aspects * int(chunk_words * 1.3))
    if op == "analyze_aspects":
        inp = min(T, node.config.get("top_k", top_k) * n_aspects * int(chunk_words * 1.3))
        return inp, 120 * n_aspects
    if op == "summarize":
        return (T if node.config.get("source") != "evidence" else min(T, top_k * chunk_words)), 40 * node.config.get("sentences", 4)
    if op in ("validate_evidence", "validate_structure", "validate_agreement", "cross_section_reasoning", "merge"):
        return 600, 60
    if op == "generate_report":
        return 900, 900
    if op == "generate_text":
        return max(150, T), int(node.config.get("max_tokens", 1200))
    return 50, 20


def estimate(spec: StrategySpec, interp: TaskInterpretation, calibration: dict | None = None) -> dict:
    calibration = calibration or {}
    T = max(interp.input_token_count, 50)
    pol = spec.policy or {}
    chunk_words, top_k = pol.get("chunk_words", 120), pol.get("top_k", 5)
    node_est, total_in, total_out, llm_in, llm_out = {}, 0, 0, 0, 0
    cost, cost_known, latency_basis = 0.0, True, set()
    cloud = False
    for n in spec.nodes:
        comp = component(n.component_id)
        tin, tout = _node_tokens(n, T, chunk_words, top_k)
        cal = calibration.get(comp.model_name if comp else n.component_id)
        if comp and cal:
            ms = cal["ms_per_1k"] * tin / 1000
            latency_basis.add("telemetry calibration")
        elif comp:
            ms = comp.base_ms + comp.ms_per_1k_tokens * tin / 1000
            latency_basis.add("default component calibration")
        else:
            ms = 10.0
        c = 0.0
        if comp and comp.model_type == "llm":
            llm_in += tin
            llm_out += tout
            cloud = cloud or comp.privacy == "cloud"
            if comp.price_in_per_mtok is None or comp.price_out_per_mtok is None:
                cost_known = False
            else:
                c = (tin * comp.price_in_per_mtok + tout * comp.price_out_per_mtok) / 1e6
        cost += c
        total_in += tin
        total_out += tout
        node_est[n.key] = {"input_tokens": tin, "output_tokens": tout, "latency_ms": round(ms, 1), "cost_usd": round(c, 6)}

    # critical path latency (longest path through the DAG; conditional branches count once)
    preds = defaultdict(list)
    for e in spec.edges:
        preds[e.target].append(e.source)
    memo: dict[str, float] = {}

    def finish(k: str) -> float:
        if k not in memo:
            memo[k] = node_est[k]["latency_ms"] + max((finish(p) for p in preds[k]), default=0.0)
        return memo[k]

    overhead = calibration.get("_overhead")
    ov = overhead["ms_per_node"] if overhead else 12.0
    latency_basis.add(f"orchestration overhead {ov:.0f} ms/node ({'measured over ' + str(overhead['samples']) + ' runs' if overhead else 'default'})")
    for v in node_est.values():
        v["latency_ms"] = round(v["latency_ms"] + ov, 1)
    crit = max(finish(n.key) for n in spec.nodes)
    serial = sum(v["latency_ms"] for v in node_est.values())

    # ---- structural quality heuristic (0-100), documented in docs/architecture.md
    ops = [n.operator for n in spec.nodes]
    tiers = [component(n.component_id).quality_tier for n in spec.nodes if n.operator in ("analyze_aspects", "generate_text", "summarize") and component(n.component_id)]
    q = 35 + 8 * max(tiers or [1])
    q += {"hybrid": 8, "tfidf": 6, "bm25": 4}.get(pol.get("retrieval") or "", 0) + min(8, top_k)
    vals = {n.operator for n in spec.nodes if n.node_type == "validation"}
    val_thresh = max((float(n.config.get("threshold", 0.5)) for n in spec.nodes if n.node_type == "validation"), default=0.5)
    has_indep = pol.get("independent_check") or any(n.key == "independent_review" for n in spec.nodes)
    vdepth = (
        "Extensive"
        if len(vals) >= 2 or has_indep or ("validate_statistics" in vals and pol.get("type") == "high_accuracy") or val_thresh >= 0.85
        else "Standard"
        if (vals & {"validate_evidence", "validate_statistics", "verify_math"}) or val_thresh >= 0.7
        else "Basic"
    )
    q += {"Extensive": 16, "Standard": 10, "Basic": 4}[vdepth]
    q += 4 if "decide" in ops else 0
    q += 6 if ops.count("analyze_aspects") > 2 or ops.count("analyze_trends") + ops.count("detect_anomalies") + ops.count("analyze_correlations") >= 3 else 0
    q += 3 if "cross_section_reasoning" in ops else 0
    q += 2 * pol.get("max_replans", 0)
    if pol.get("type") == "exact":
        q = 95
    q = min(100, q)
    q_label = "Very High" if q >= 80 else "High" if q >= 68 else "Moderate" if q >= 55 else "Basic"

    n_fallback = sum(1 for n in spec.nodes if n.config.get("fallbacks"))
    retries = pol.get("retries", 0)
    rel_score = n_fallback * 2 + retries * 2 + pol.get("max_replans", 0) * 3 + len(vals) * 2
    rel_label = "High" if rel_score >= 12 else "Medium" if rel_score >= 6 else "Low"
    parallel_width = max((sum(1 for e in spec.edges if e.source == n.key) for n in spec.nodes), default=1)
    complexity_pts = len(spec.nodes) + len(spec.edges) / 2
    complexity = "High" if complexity_pts >= 20 else "Medium" if complexity_pts >= 11 else "Low"
    llm_nodes = [n.key for n in spec.nodes if (component(n.component_id) or None) and component(n.component_id).model_type == "llm"]

    return {
        "nodes": node_est,
        "stages": len(spec.nodes),
        "edges": len(spec.edges),
        "parallel_width": parallel_width,
        "tokens": {"processed_local_count": total_in, "llm_input": llm_in, "llm_output": llm_out,
                   "basis": f"estimated from {T} input tokens (local count) and node rules"},
        "latency_ms": {"critical_path": round(crit, 1), "serial_sum": round(serial, 1), "basis": ", ".join(sorted(latency_basis)) or "default"},
        "cost_usd": {"value": round(cost, 6) if cost_known else None,
                     "basis": "configured provider pricing x estimated tokens" if llm_nodes else "local components only (no provider cost)",
                     "known": cost_known},
        "quality": {"score": q, "label": q_label, "basis": "structural heuristic: model tier, retrieval method/depth, validation depth, branching, replanning budget"},
        "reliability": {"score": rel_score, "label": rel_label, "basis": f"{n_fallback} nodes with fallbacks, {retries} retries/node, {pol.get('max_replans', 0)} replans, {len(vals)} validators"},
        "validation_depth": vdepth,
        "validators": sorted(vals),
        "complexity": complexity,
        "privacy": {"label": "Data leaves server (cloud LLM)" if cloud else "All processing local", "cloud_nodes": llm_nodes if cloud else []},
        "processing_modes": {"llm_nodes": llm_nodes, "deterministic_nodes": [n.key for n in spec.nodes if n.key not in llm_nodes]},
    }


def recommend(metrics_by_id: dict[int, dict], names: dict[int, str], interp_constraints: dict) -> tuple[int | None, str, dict[int, list[str]]]:
    quality_pref = interp_constraints.get("quality", "balanced")
    weights = {"fast": (0.25, 0.4, 0.35), "balanced": (0.5, 0.25, 0.25), "high": (0.75, 0.125, 0.125)}[quality_pref]
    max_lat = interp_constraints.get("max_latency_s")
    budget = interp_constraints.get("max_budget_usd")
    privacy = interp_constraints.get("privacy")
    violations: dict[int, list[str]] = {}
    for sid, m in metrics_by_id.items():
        v = []
        if max_lat and m["latency_ms"]["critical_path"] / 1000 > max_lat:
            v.append(f"estimated latency {m['latency_ms']['critical_path'] / 1000:.1f}s exceeds the {max_lat}s limit")
        cost = m["cost_usd"]["value"]
        if budget is not None and (cost is None and m["processing_modes"]["llm_nodes"] or (cost or 0) > budget):
            v.append("cost unknown or above budget")
        if privacy == "local_only" and m["privacy"]["cloud_nodes"]:
            v.append("uses cloud models but privacy is local-only")
        violations[sid] = v
    eligible = [s for s in metrics_by_id if not violations[s]]
    if not eligible:
        return None, "No strategy satisfies all constraints; review the flagged violations or relax the constraints.", violations
    ref_lat = (max_lat or 30) * 1000
    ref_cost = budget if budget else 1.0
    util = {}
    for s in eligible:
        m = metrics_by_id[s]
        lat_pen = m["latency_ms"]["critical_path"] / (m["latency_ms"]["critical_path"] + ref_lat)
        c = m["cost_usd"]["value"] or 0.0
        cost_pen = c / (c + ref_cost)
        util[s] = weights[0] * m["quality"]["score"] / 100 - weights[1] * lat_pen - weights[2] * cost_pen
    best = max(util, key=util.get)
    bm = metrics_by_id[best]
    all_local_cheap = all((metrics_by_id[s]["cost_usd"]["value"] or 0) == 0 for s in eligible) and all(metrics_by_id[s]["latency_ms"]["critical_path"] < 5000 for s in eligible)
    why = [f"'{names[best]}' has the best utility for a '{quality_pref}' quality preference "
           f"(quality {bm['quality']['score']}/100 · {bm['validation_depth'].lower()} validation · est. {bm['latency_ms']['critical_path'] / 1000:.2f}s critical path"
           + (f" · ${bm['cost_usd']['value']:.4f}" if bm["cost_usd"]["value"] else " · no provider cost") + ")."]
    if all_local_cheap:
        why.append("All alternatives run locally at zero provider cost with sub-5s estimated latency, so the quality heuristic dominates the trade-off.")
    others = sorted((s for s in eligible if s != best), key=lambda s: -util[s])
    for s in others:
        m = metrics_by_id[s]
        why.append(f"'{names[s]}': quality {m['quality']['score']}, {m['stages']} stages, {m['validation_depth'].lower()} validation"
                   + (f" — faster ({m['latency_ms']['critical_path'] / 1000:.2f}s)" if m["latency_ms"]["critical_path"] < bm["latency_ms"]["critical_path"] else "") + ".")
    for s, v in violations.items():
        if v:
            why.append(f"'{names[s]}' excluded: {'; '.join(v)}.")
    return best, " ".join(why), violations
