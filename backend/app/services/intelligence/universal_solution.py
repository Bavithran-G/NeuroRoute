"""Universal Adaptive Solution Contract (Sections A-M), dynamic Mermaid diagrams,
and strict separation of Projected Solution Resources vs. Actual NeuroRoute Consumption.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import (
    Execution,
    ExecutionNode,
    ReplanningEvent,
    Strategy,
    Telemetry,
    ValidationResult,
)
from app.services.intelligence.task_classifier import detect_domain


def _safe_id(raw: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    return f"n_{s}" if not s or s[0].isdigit() else s


def _safe_label(text: str, max_len: int = 52) -> str:
    clean = re.sub(r'["`\[\]{}()<>]', "", str(text)).replace("\n", " ").strip()
    if len(clean) > max_len:
        clean = clean[: max_len - 1].rstrip() + "…"
    return clean or "step"


def _architecture_mermaid(domain: str, complexity: str, interp: dict, req_text: str) -> str | None:
    """Dynamically build a proposed solution architecture diagram tailored to the domain and complexity."""
    if domain == "mathematical":
        return None
    if domain == "general_knowledge" and complexity == "low":
        return None

    lines = ["flowchart LR"]
    if domain == "software_development":
        lines += [
            '  Client["Client / Caller"] --> Gateway["API Gateway & Auth"]',
            '  Gateway --> RateLimit["Rate Limiter / Policy Guard"]',
            '  RateLimit --> Core["Core Application Service"]',
            '  Core --> Store[("Primary Database / Cache")]',
            '  Core --> Obs["Logging, Metrics & Health Checks"]',
        ]
    elif domain == "machine_learning":
        lines += [
            '  Ingest["Data & Feature Ingestion"] --> Prep["Preprocessing & Validation"]',
            '  Prep --> Train["Model Training / Fine-Tuning"]',
            '  Train --> Eval["Offline Evaluation & Calibration"]',
            '  Eval --> Registry["Model Registry"]',
            '  Registry --> Serve["Inference Service"] --> Monitor["Drift & Latency Monitor"]',
        ]
    elif domain == "audio_processing":
        lines += [
            '  AudioIn["Audio Stream / File Input"] --> Pre["VAD & Noise Normalization"]',
            '  Pre --> ASR["Speech-to-Text (ASR)"]',
            '  Pre --> Diar["Speaker Embedding & Clustering"]',
            '  ASR --> Align["Transcript-Speaker Alignment"]',
            '  Diar --> Align',
            '  Align --> Post["Structured Output & QA Validation"]',
        ]
    elif domain == "image_understanding":
        lines += [
            '  ImgIn["Image / Document Input"] --> Pre["Resize, Normalize & EXIF Strip"]',
            '  Pre --> Vision["Vision / OCR Encoder"]',
            '  Vision --> Reason["Structured Extraction / Reasoning"]',
            '  Reason --> Verify["Schema & Confidence Check"] --> Out["Structured Output"]',
        ]
    elif domain == "data_analysis":
        lines += [
            '  CSV["Tabular Dataset"] --> Profile["Schema & Statistical Profiler"]',
            '  Profile --> Trends["Trend & Regression Engine"]',
            '  Profile --> Anom["Anomaly Detector (z-score)"]',
            '  Profile --> Corr["Correlation Matrix"]',
            '  Trends & Anom & Corr --> Verify["Independent Recomputation"] --> Report["Charts & Report"]',
        ]
    elif domain == "research_paper":
        lines += [
            '  Docs["Attached Documents"] --> Extract["Text & Section Extractor"]',
            '  Extract --> Index["Chunking & Hybrid Retrieval Index"]',
            '  Index --> Analyze["Aspect & Evidence Analyzer"]',
            '  Analyze --> Verify["Claim-Evidence & Agreement Validator"] --> Report["Cited Research Report"]',
        ]
    elif domain == "business_planning":
        lines += [
            '  Brief["Market & Product Inputs"] --> Market["Market Sizing & ICP Analysis"]',
            '  Market --> Model["Unit Economics & Pricing Model"]',
            '  Market --> GTM["Go-to-Market & Channel Plan"]',
            '  Model & GTM --> Risk["Risk & Sensitivity Review"] --> Plan["Executive Plan & Roadmap"]',
        ]
    else:
        # Adaptive multi-step synthesis for medium/high general requests
        lines += [
            '  Input["User Request & Constraints"] --> Decomp["Objective & Aspect Decomposition"]',
            '  Decomp --> Synth["Reasoning & Synthesis Engine"]',
            '  Synth --> Check["Structural & Consistency Check"] --> Out["Deliverable"]',
        ]
    return "\n".join(lines)


def _workflow_mermaid(interp: dict) -> str:
    """Dynamically generate the execution workflow diagram from TaskInterpretation.steps."""
    steps = interp.get("steps") or []
    if not steps:
        return 'flowchart TD\n  s_input["Input"] --> s_exec["Execute"] --> s_out["Output"]'
    lines = ["flowchart TD"]
    for st in steps:
        sid = _safe_id(st["id"])
        lbl = _safe_label(f"{st['name']} ({st.get('capability', 'step')})")
        lines.append(f'  {sid}["{lbl}"]')
    for st in steps:
        sid = _safe_id(st["id"])
        for dep in st.get("depends_on") or []:
            lines.append(f"  {_safe_id(dep)} --> {sid}")
    return "\n".join(lines)


def _execution_graph_mermaid(g: Any) -> str:
    """Dynamically generate the adaptive inference execution graph from RuntimeGraph."""
    lines = ["flowchart LR"]
    for key, n in g.nodes.items():
        nid = _safe_id(key)
        mode = (n.config or {}).get("_mode_used") or ("llm" if "/" in n.component_id and not n.component_id.startswith("local/") else "tool")
        tag = "LLM" if mode == "llm" else ("Validator" if n.node_type == "validation" else "Tool")
        replan_tag = " · replan" if n.added_by_replan else ""
        lbl = _safe_label(f"{n.name} [{tag} | {n.status}{replan_tag}]", 56)
        if n.node_type == "validation":
            lines.append(f'  {nid}{{"{lbl}"}}')
        elif n.node_type == "conditional_decision":
            lines.append(f'  {nid}{{"{lbl}"}}')
        else:
            lines.append(f'  {nid}["{lbl}"]')

    for e in g.edges:
        s_id = _safe_id(e.source)
        t_id = _safe_id(e.target)
        if e.removed:
            lines.append(f'  {s_id} -. "replaced" .-> {t_id}')
        elif e.dependency_type == "conditional":
            cond = _safe_label(e.condition or "branch", 20)
            if e.active:
                lines.append(f'  {s_id} -- "{cond}" --> {t_id}')
            else:
                lines.append(f'  {s_id} -. "{cond} (skipped)" .-> {t_id}')
        else:
            lines.append(f"  {s_id} --> {t_id}")
    return "\n".join(lines)


def _strategy_spec_mermaid(spec: Any) -> str:
    """Dynamically generate a Mermaid execution graph from a Phase 1 StrategySpec (before execution)."""
    lines = ["flowchart LR"]
    for n in spec.nodes:
        nid = _safe_id(n.key)
        is_llm = "/" in n.component_id and not n.component_id.startswith("local/")
        tag = "LLM" if is_llm else ("Validator" if n.node_type == "validation" else "Tool")
        lbl = _safe_label(f"{n.name} [{tag}]", 52)
        if n.node_type in ("validation", "conditional_decision"):
            lines.append(f'  {nid}{{"{lbl}"}}')
        else:
            lines.append(f'  {nid}["{lbl}"]')
    for e in spec.edges:
        s_id = _safe_id(e.source)
        t_id = _safe_id(e.target)
        if e.dependency_type == "conditional":
            cond = _safe_label(e.condition or "branch", 20)
            lines.append(f'  {s_id} -- "{cond}" --> {t_id}')
        else:
            lines.append(f"  {s_id} --> {t_id}")
    return "\n".join(lines)


def build_phase1_proposal(
    req_text: str,
    interp: dict[str, Any],
    spec: Any,
    all_specs_summary: list[dict[str, Any]],
    recommendation_reason: str,
) -> dict[str, Any]:
    """Phase 1 (BEFORE Execute): Invoke planning LLM (if available) to generate the complete
    proposed solution, architecture, workflow, projected resources, and planning consumption.
    """
    import time
    from app.core.config import settings
    from app.services.providers import llm_service

    att_kinds = [i.get("kind", "") for i in (interp.get("inputs_detected") or [])]
    task_cat = interp.get("task_category") or "general_generation"
    domain = detect_domain(req_text, att_kinds, task_cat)
    complexity = interp.get("complexity") or "medium"
    privacy = (interp.get("constraints") or {}).get("privacy", "standard")

    arch_mermaid = _architecture_mermaid(domain, complexity, interp, req_text)
    wf_mermaid = _workflow_mermaid(interp)
    exec_graph_mermaid = _strategy_spec_mermaid(spec)
    projected = _projected_resources(domain, complexity, interp)

    # Invoke configured planning LLM (or honest deterministic fallback)
    t0 = time.perf_counter()
    llms = llm_service.usable_llms(privacy)
    planning_mode = "deterministic_fallback"
    planning_model = "neuroroute-local/policy-planner"
    planning_provider = "neuroroute-local"
    plan_in_tok = 0
    plan_out_tok = 0
    plan_calls = 0
    plan_cost: float | None = 0.0
    proposed_solution_md = ""
    architecture_narrative = ""
    solution_complexity = f"`{complexity}` ({interp.get('complexity_basis', 'rule-based assessment')})"

    if llms:
        comp = llms[0]
        sys_prompt = (
            "You are NeuroRoute's Phase-1 Principal Solutions Architect. "
            "Before execution, design the complete proposed solution for the user's request. "
            "Return concise, well-structured Markdown covering: "
            "1) Proposed Solution & Technical Approach, "
            "2) Recommended Architecture & Component Justification, "
            "3) Complexity Assessment of the Proposed Solution, "
            "4) Key Implementation Steps & Risks. "
            "Tailor depth to the request's real complexity (keep simple math/Q&A concise). "
            "Never invent runtime measurements."
        )
        user_prompt = (
            f"Request: {req_text}\n"
            f"Domain: {domain} | Category: {task_cat} | Initial Complexity: {complexity}\n"
            f"Selected Strategy: {spec.name} ({spec.strategy_type}) with {len(spec.nodes)} planned nodes: "
            + ", ".join(f"{n.name} ({n.component_id})" for n in spec.nodes[:12])
        )
        try:
            res = llm_service.complete_with_fallback(comp, sys_prompt, user_prompt, privacy=privacy, max_tokens=1400, timeout=30)
            planning_mode = "llm"
            planning_model = res.model
            planning_provider = res.provider
            plan_in_tok = res.input_tokens or 0
            plan_out_tok = res.output_tokens or 0
            plan_calls = 1
            pin, pout = settings.price_for(res.model)
            plan_cost = round((plan_in_tok * pin + plan_out_tok * pout) / 1e6, 6) if (pin is not None and pout is not None) else None
            proposed_solution_md = res.text.strip()
            architecture_narrative = f"Architecture designed by `{res.provider}/{res.model}` for `{domain}` ({complexity} complexity)."
        except Exception as e:
            proposed_solution_md = (
                f"> **Deterministic Phase-1 Proposal (LLM planning fallback: {str(e)[:120]}).** "
                "The planned DAG and resource estimates below were composed deterministically.\n\n"
                f"**Objective:** {interp.get('primary_objective') or req_text}\n\n"
                f"**Planned Strategy:** `{spec.name}` ({len(spec.nodes)} nodes, {len(spec.edges)} edges)."
            )
            architecture_narrative = f"Deterministic architecture template for `{domain}` ({complexity} complexity)."
    else:
        proposed_solution_md = (
            "> **Deterministic Phase-1 Proposal — no language model configured.** "
            "The planned execution graph, workflow, and resource estimates below were composed by NeuroRoute's deterministic planner.\n\n"
            f"**Objective:** {interp.get('primary_objective') or req_text}\n\n"
            f"**Planned Strategy:** `{spec.name}` — {spec.description}"
        )
        architecture_narrative = (
            f"Deterministic architecture for `{domain}` ({complexity} complexity)."
            if arch_mermaid
            else "Direct single-step execution; no multi-component architecture required."
        )

    plan_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    planning_consumption = {
        "mode": planning_mode,
        "provider": planning_provider,
        "model": planning_model,
        "api_calls": plan_calls,
        "input_tokens": plan_in_tok,
        "output_tokens": plan_out_tok,
        "total_tokens": plan_in_tok + plan_out_tok,
        "latency_ms": plan_latency_ms,
        "cost_usd": plan_cost,
    }

    tech_table = [
        {"node": n.name, "operator": n.operator, "component": n.component_id, "rationale": n.rationale}
        for n in spec.nodes
    ]
    roadmap = [
        {"step": idx, "name": st["name"], "capability": st.get("capability", "step"), "rationale": st.get("rationale", "")}
        for idx, st in enumerate(interp.get("steps") or [], 1)
    ]

    return {
        "ready": True,
        "domain": domain,
        "task_category": task_cat,
        "solution_complexity": complexity,
        "solution_complexity_detail": solution_complexity,
        "input_understanding": {
            "primary_objective": interp.get("primary_objective") or req_text,
            "expected_output": interp.get("expected_output", "Structured Markdown report"),
            "required_capabilities": interp.get("required_capabilities") or [],
            "constraints": interp.get("constraints") or {},
            "unavailable_capabilities": interp.get("unavailable_capabilities") or [],
            "validation_requirements": interp.get("validation_requirements") or [],
        },
        "proposed_solution_markdown": proposed_solution_md,
        "alternatives": all_specs_summary,
        "recommendation_reason": recommendation_reason,
        "architecture_narrative": architecture_narrative,
        "architecture_mermaid": arch_mermaid,
        "workflow_mermaid": wf_mermaid,
        "execution_graph_mermaid": exec_graph_mermaid,
        "technologies": tech_table,
        "roadmap": roadmap,
        "projected_resources": projected,
        "planning_consumption": planning_consumption,
    }


def _projected_resources(domain: str, complexity: str, interp: dict) -> dict[str, Any]:
    """Build projected solution requirements (clearly marked estimated, never mixed with NeuroRoute actuals)."""
    if domain == "mathematical":
        return {
            "applicable": False,
            "reason": "Direct arithmetic evaluation requires no dedicated deployment infrastructure or ongoing token budget.",
            "scenarios": None,
        }
    if domain == "general_knowledge" and complexity == "low":
        return {
            "applicable": False,
            "reason": "Single-turn conceptual explanation requires no persistent infrastructure; only per-query LLM inference if an LLM is used.",
            "scenarios": None,
        }

    # Proportional scenarios for engineering / ML / data / research / business workloads
    mult = {"low": 0.5, "medium": 1.0, "high": 2.0}.get(complexity, 1.0)
    profiles = {
        "software_development": {
            "dev_effort": f"{int(10 * mult)}–{int(25 * mult)} engineering hours (MVP)",
            "dev_llm_tokens": "150k–600k tokens (coding/review assistance, optional)",
            "runtime_tokens": "Not applicable unless AI endpoints are embedded",
            "compute": f"{int(2 * mult)} vCPU, {int(2 * mult)}–{int(4 * mult)} GB RAM, 20 GB SSD",
            "latency": "20–120 ms p95 API latency; 100–500 req/s per instance",
            "concurrency": "50–250 concurrent requests",
            "cost": {"low": "$15–$40/mo", "expected": "$60–$180/mo", "high": "$350–$900/mo"},
        },
        "machine_learning": {
            "dev_effort": f"{int(20 * mult)}–{int(50 * mult)} engineering hours",
            "dev_llm_tokens": "200k–800k tokens (experimentation/eval scripts, optional)",
            "runtime_tokens": "0–2k tokens/req (only if LLM stage included)",
            "compute": "Training: 1× T4/L4 GPU (16–24 GB VRAM); Serving: 4 vCPU, 8–16 GB RAM",
            "latency": "80–600 ms/req inference depending on batching",
            "concurrency": "10–60 concurrent inference jobs",
            "cost": {"low": "$40–$100/mo", "expected": "$150–$450/mo", "high": "$800–$2,000/mo"},
        },
        "audio_processing": {
            "dev_effort": f"{int(24 * mult)}–{int(55 * mult)} engineering hours",
            "dev_llm_tokens": "200k–700k tokens (pipeline & alignment scripts, optional)",
            "runtime_tokens": "0–1.5k tokens/audio-min (only for post-ASR summarization)",
            "compute": "4–8 vCPU, 16 GB RAM, 1× T4/L4 GPU for real-time ASR + diarization, 50 GB object storage",
            "latency": "0.15×–0.4× real-time factor on GPU (e.g. 60s audio in 9–24s)",
            "concurrency": "4–20 concurrent audio streams",
            "cost": {"low": "$30–$90/mo", "expected": "$140–$380/mo", "high": "$700–$1,800/mo"},
        },
        "image_understanding": {
            "dev_effort": f"{int(16 * mult)}–{int(40 * mult)} engineering hours",
            "dev_llm_tokens": "150k–500k tokens (prompt/schema tuning, optional)",
            "runtime_tokens": "~1k–3k multimodal tokens/image",
            "compute": "2–4 vCPU, 8 GB RAM (API-backed VLM) or 1× L4 GPU (self-hosted), 30 GB storage",
            "latency": "400 ms–2.5 s per image",
            "concurrency": "10–50 concurrent image requests",
            "cost": {"low": "$20–$60/mo", "expected": "$100–$300/mo", "high": "$500–$1,500/mo"},
        },
        "business_planning": {
            "dev_effort": f"{int(6 * mult)}–{int(16 * mult)} analyst hours",
            "dev_llm_tokens": "50k–200k tokens (drafting & sensitivity analysis)",
            "runtime_tokens": "Not applicable (one-off strategic deliverable)",
            "compute": "Standard workstation / spreadsheet tooling",
            "latency": "Not applicable",
            "concurrency": "Not applicable",
            "cost": {"low": "$0–$20 (one-off)", "expected": "$20–$100", "high": "$100–$500"},
        },
    }
    base = profiles.get(
        domain,
        {
            "dev_effort": f"{int(4 * mult)}–{int(12 * mult)} hours",
            "dev_llm_tokens": "20k–100k tokens (optional)",
            "runtime_tokens": "500–4,000 tokens/run (when LLM-backed)",
            "compute": "2 vCPU, 2–4 GB RAM, 10 GB storage",
            "latency": "0.2–3.0 s per run",
            "concurrency": "5–30 concurrent runs",
            "cost": {"low": "$0–$15/mo", "expected": "$20–$80/mo", "high": "$100–$350/mo"},
        },
    )
    return {
        "applicable": True,
        "assumptions": f"Estimated for domain '{domain.replace('_', ' ')}' at '{complexity}' complexity; actuals depend on traffic volume, self-hosted vs. managed APIs, and SLA targets.",
        **base,
    }


def _actual_analytics(db: Session, ex: Execution, g: Any) -> dict[str, Any]:
    """Collect strictly measured NeuroRoute execution analytics from persisted DB records."""
    tel_rows = db.scalars(select(Telemetry).where(Telemetry.execution_id == ex.id).order_by(Telemetry.id)).all()
    rep_rows = db.scalars(select(ReplanningEvent).where(ReplanningEvent.execution_id == ex.id).order_by(ReplanningEvent.id)).all()
    val_rows = db.scalars(select(ValidationResult).where(ValidationResult.execution_id == ex.id).order_by(ValidationResult.id)).all()
    node_rows = db.scalars(select(ExecutionNode).where(ExecutionNode.execution_id == ex.id)).all()

    by_model: dict[str, dict[str, Any]] = {}
    llm_in, llm_out, llm_calls = 0, 0, 0
    local_in, local_out, tool_calls = 0, 0, 0
    unknown_cost = False
    actual_cost_sum = 0.0

    for t in tel_rows:
        is_llm = t.processing_mode == "llm"
        tin = t.input_tokens or 0
        tout = t.output_tokens or 0
        if is_llm:
            llm_calls += 1
            if t.token_source == "provider_reported":
                llm_in += tin
                llm_out += tout
        else:
            tool_calls += 1
            local_in += tin
            local_out += tout

        if t.cost_basis.startswith("unknown"):
            unknown_cost = True
        else:
            actual_cost_sum += float(t.actual_cost or 0.0)

        entry = by_model.setdefault(
            f"{t.provider}/{t.model}",
            {
                "provider": t.provider,
                "model": t.model,
                "mode": t.processing_mode,
                "calls": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "token_source": t.token_source or "none",
                "latency_ms": 0.0,
                "cost_usd": 0.0,
                "cost_known": True,
            },
        )
        entry["calls"] += 1
        entry["input_tokens"] += tin
        entry["output_tokens"] += tout
        entry["latency_ms"] = round(entry["latency_ms"] + float(t.duration or 0.0), 2)
        if t.cost_basis.startswith("unknown"):
            entry["cost_known"] = False
        else:
            entry["cost_usd"] = round(entry["cost_usd"] + float(t.actual_cost or 0.0), 6)

    retries = sum(max(0, (n.attempts or 1) - 1) for n in node_rows)
    return {
        "total_duration_ms": round(float(ex.total_duration or 0.0), 2),
        "llm_calls": llm_calls,
        "llm_input_tokens": llm_in,
        "llm_output_tokens": llm_out,
        "llm_total_tokens": llm_in + llm_out,
        "tool_calls": tool_calls,
        "local_word_piece_tokens": local_in + local_out,
        "retries": retries,
        "replans": len(rep_rows),
        "verification_calls": len(val_rows),
        "actual_cost_usd": None if unknown_cost else round(actual_cost_sum, 6),
        "per_model": list(by_model.values()),
        "replan_details": [{"action": r.action, "reason": r.reason} for r in rep_rows],
        "validations": [{"node": v.node_id, "type": v.validation_type, "result": v.result, "score": v.score, "explanation": v.explanation} for v in val_rows],
    }


def enrich_final_report(
    db: Session,
    ex: Execution,
    g: Any,
    req_ctx: dict[str, Any],
    estimates: dict[str, Any],
    base_report: dict[str, Any],
) -> dict[str, Any]:
    """Wrap the operator output in the Universal Output Contract (Sections A-M)."""
    interp = req_ctx.get("interpretation") or (ex.request.structured_interpretation if ex.request else None) or {}
    req_text = req_ctx.get("text") or (ex.request.original_request if ex.request else "")
    att_kinds = [i.get("kind", "") for i in (interp.get("inputs_detected") or [])]
    task_cat = interp.get("task_category") or "general_generation"
    domain = detect_domain(req_text, att_kinds, task_cat)
    complexity = interp.get("complexity") or "medium"

    # Alternative strategies from the same request
    alt_strategies = db.scalars(
        select(Strategy).where(Strategy.request_id == ex.request_id, Strategy.generation_batch == ex.strategy.generation_batch).order_by(Strategy.id)
    ).all()

    actual = _actual_analytics(db, ex, g)
    phase1_proposal = (ex.strategy.comparison_metrics or {}).get("proposal") or {}
    projected = phase1_proposal.get("projected_resources") or _projected_resources(domain, complexity, interp)
    planning_consumption = phase1_proposal.get("planning_consumption")
    arch_mermaid = phase1_proposal.get("architecture_mermaid") if "architecture_mermaid" in phase1_proposal else _architecture_mermaid(domain, complexity, interp, req_text)
    wf_mermaid = phase1_proposal.get("workflow_mermaid") or _workflow_mermaid(interp)
    exec_mermaid = _execution_graph_mermaid(g)

    base_md = (base_report.get("markdown") or "").strip()
    base_js = dict(base_report.get("json") or {})

    # Build Universal Output Contract Markdown (A - M)
    md: list[str] = [f"# {base_js.get('title') or interp.get('primary_objective') or 'NeuroRoute Solution Report'}", ""]

    # A. Input Understanding
    md += [
        "## A. Input Understanding",
        f"- **Objective:** {interp.get('primary_objective') or req_text}",
        f"- **Detected Domain / Category:** `{domain}` / `{task_cat}`",
        f"- **Complexity:** `{complexity}` ({interp.get('complexity_basis', 'rule-based assessment')})",
        f"- **Expected Output:** {interp.get('expected_output', 'Structured Markdown report')}",
        "",
    ]

    # B. Problem Analysis and Requirements
    reqs_list = interp.get("required_capabilities") or []
    constraints = interp.get("constraints") or {}
    unavail = interp.get("unavailable_capabilities") or []
    md += [
        "## B. Problem Analysis and Requirements",
        f"- **Required Capabilities:** {', '.join(f'`{c}`' for c in reqs_list) or 'None'}",
        f"- **Constraints:** quality=`{constraints.get('quality', 'balanced')}`, privacy=`{constraints.get('privacy', 'standard')}`",
        f"- **Validation Requirements:** {', '.join(interp.get('validation_requirements') or ['structural check'])}",
    ]
    if unavail:
        md.append("- **Capability Gaps Identified:** " + "; ".join(f"`{u['capability']}` ({u['reason']})" for u in unavail))
    md.append("")

    # C. Proposed Solution (includes core operator findings/draft/math/data)
    md += ["## C. Proposed Solution", "", base_md, ""]

    # D. Alternative Solutions and Comparison
    md += ["## D. Alternative Solutions and Comparison"]
    if len(alt_strategies) <= 1:
        md += [f"Only one viable strategy (`{ex.strategy.name}`) was generated for this request.", ""]
    else:
        md += ["| Strategy | Type | Est. Quality | Est. Latency | Est. Cost | Selected |", "|---|---|---|---|---|---|"]
        for s in alt_strategies:
            m = s.comparison_metrics or {}
            q = (m.get("quality") or {}).get("score", "Unavailable")
            lat = (m.get("latency_ms") or {}).get("critical_path")
            lat_s = f"{lat:.1f} ms" if lat is not None else "Unavailable"
            cost_v = (m.get("cost_usd") or {}).get("value")
            cost_s = f"${cost_v:.4f}" if cost_v is not None else "Unavailable"
            sel = "Yes" if s.id == ex.strategy_id else "No"
            md.append(f"| {s.name} | `{s.strategy_type}` | {q} | {lat_s} | {cost_s} | {sel} |")
        md.append("")

    # E. Recommended Architecture
    md += ["## E. Recommended Architecture"]
    if arch_mermaid:
        md += ["```mermaid", arch_mermaid, "```", ""]
    else:
        md += ["*Not applicable: this request is direct/single-step and does not require a multi-component system architecture.*", ""]

    # F. Dynamic Execution Workflow
    md += ["## F. Dynamic Execution Workflow", "```mermaid", wf_mermaid, "```", ""]

    # G. Visual Execution Graph
    md += ["## G. Visual Execution Graph (NeuroRoute Adaptive Pathway)", "```mermaid", exec_mermaid, "```", ""]

    # H. Technology, Model and Tool Selection
    md += ["## H. Technology, Model and Tool Selection", "| Component | Provider | Mode | Calls |", "|---|---|---|---|"]
    for pm in actual["per_model"]:
        md.append(f"| `{pm['model']}` | `{pm['provider']}` | `{pm['mode']}` | {pm['calls']} |")
    md.append("")

    # I. Detailed Implementation Roadmap
    md += ["## I. Detailed Implementation Roadmap"]
    if domain == "mathematical" or (domain == "general_knowledge" and complexity == "low"):
        md += ["*Not applicable: no multi-phase engineering implementation roadmap is required for this request.*", ""]
    else:
        for idx, st in enumerate(interp.get("steps") or [], 1):
            md.append(f"{idx}. **{st['name']}** (`{st.get('capability', 'step')}`): {st.get('rationale', '')}")
        md.append("")

    # J. Projected Resource and Cost Estimation (strictly separated)
    md += ["## J. Projected Resource and Cost Estimation *(Estimated — Solution Target)*"]
    if not projected["applicable"]:
        md += [f"*Not applicable:* {projected['reason']}", ""]
    else:
        c = projected["cost"]
        md += [
            f"> **Assumptions:** {projected['assumptions']}",
            "",
            "| Dimension | Projected Estimate |",
            "|---|---|",
            f"| Development Effort | {projected['dev_effort']} |",
            f"| Dev-Assistance LLM Budget | {projected['dev_llm_tokens']} |",
            f"| Expected Runtime Token Consumption | {projected['runtime_tokens']} |",
            f"| Compute (CPU/GPU/RAM/Storage) | {projected['compute']} |",
            f"| Expected Latency / Throughput | {projected['latency']} |",
            f"| Concurrent Workloads | {projected['concurrency']} |",
            f"| Operating Cost (Low / Expected / High) | {c['low']} / {c['expected']} / {c['high']} |",
            "",
        ]

    # K. Actual NeuroRoute Execution Analytics (strictly measured)
    cost_actual_str = f"${actual['actual_cost_usd']:.6f}" if actual["actual_cost_usd"] is not None else "Unavailable (pricing not configured or local compute)"
    plan_line = (
        f"| Phase-1 Planning Consumption ({planning_consumption['provider']}/{planning_consumption['model']}) | "
        f"{planning_consumption['total_tokens']} tokens ({planning_consumption['api_calls']} API call(s), {planning_consumption['latency_ms']} ms) |"
        if planning_consumption
        else "| Phase-1 Planning Consumption | Unavailable |"
    )
    md += [
        "## K. Actual NeuroRoute Execution Analytics *(Measured — Platform Execution)*",
        "| Metric | Measured Value |",
        "|---|---|",
        plan_line,
        f"| Total Measured Execution Latency | {actual['total_duration_ms']} ms |",
        f"| LLM API Calls | {actual['llm_calls']} |",
        f"| Actual LLM Tokens (provider-reported) | {actual['llm_total_tokens']} (in: {actual['llm_input_tokens']}, out: {actual['llm_output_tokens']}) |",
        f"| Deterministic Tool Calls | {actual['tool_calls']} (local word-piece count: {actual['local_word_piece_tokens']}, not LLM tokens) |",
        f"| Retries / Adaptive Replans | {actual['retries']} retries / {actual['replans']} replan(s) |",
        f"| Verification Calls | {actual['verification_calls']} |",
        f"| Actual API Cost | {cost_actual_str} |",
        "",
    ]

    # L. Verification, Confidence and Limitations
    md += [
        "## L. Verification, Confidence and Limitations",
        f"- **Confidence State:** `{ex.confidence_state or 'Unverified'}`",
    ]
    if actual["validations"]:
        for v in actual["validations"]:
            md.append(f"- **Validator `{v['node']}` ({v['type']}):** `{v['result']}` (score: {v['score']}) — {v['explanation']}")
    else:
        md.append("- **Validators:** No validator nodes ran for this strategy.")
    if unavail:
        md.append("- **Limitations:** " + "; ".join(f"{u['capability']}: {u['impact']}" for u in unavail))
    if actual["llm_calls"] == 0:
        md.append("- **Provenance Limitation:** No language model was executed; outputs were produced by deterministic local components.")
    md.append("")

    # M. Final Recommendation
    rec_reason = (ex.strategy.comparison_metrics or {}).get("recommendation_reason") or f"Executed `{ex.strategy.name}` with confidence `{ex.confidence_state}`."
    md += ["## M. Final Recommendation", rec_reason, ""]

    full_markdown = "\n".join(md)
    base_js["universal_contract"] = {
        "domain": domain,
        "complexity": complexity,
        "architecture_mermaid": arch_mermaid,
        "workflow_mermaid": wf_mermaid,
        "execution_graph_mermaid": exec_mermaid,
        "planning_consumption": planning_consumption,
        "projected_resources": projected,
        "actual_analytics": actual,
        "sections": ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"],
    }
    return {
        **base_report,
        "markdown": full_markdown,
        "json": base_js,
    }
