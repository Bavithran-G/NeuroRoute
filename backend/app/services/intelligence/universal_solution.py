"""Universal Adaptive Solution Contract (Sections A-M), Three-Approach Planning,
strict 4-Graph Separation (Architecture, Solution Workflow, Inference Graph, Execution Graph),
and strict 3-Way Resource Accounting (Planning, Projected, Actual).
"""
from __future__ import annotations

import re
import time
from typing import Any

from pydantic import BaseModel, Field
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


def _safe_label(text: str, max_len: int = 54) -> str:
    clean = re.sub(r'["`\[\]{}()<>]', "", str(text)).replace("\n", " ").strip()
    if len(clean) > max_len:
        clean = clean[: max_len - 1].rstrip() + "…"
    return clean or "step"


def _architecture_mermaid(domain: str, complexity: str, strategy_type: str = "balanced") -> str | None:
    """GRAPH 1: Proposed Solution Architecture tailored to domain, complexity, and strategy."""
    if domain == "mathematical":
        return None
    if domain == "general_knowledge" and complexity == "low":
        return None

    lines = ["flowchart LR"]
    if domain == "software_development":
        if strategy_type == "cost_efficient":
            lines += [
                '  Client["Client"] --> App["Single-Service API (FastAPI)"]',
                '  App --> Store[("SQLite / Embedded Cache")]',
                '  App --> Logs["Structured Logs"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  Client["Client"] --> LB["API Gateway & Auth"]',
                '  LB --> RL["Distributed Rate Limiter (Redis)"]',
                '  RL --> SvcA["Core Service Replica A"]',
                '  RL --> SvcB["Core Service Replica B"]',
                '  SvcA & SvcB --> DB[("Primary DB + Read Replica")]',
                '  SvcA & SvcB --> Obs["Tracing, Metrics & Alerting"]',
            ]
        else:
            lines += [
                '  Client["Client"] --> Gateway["API Gateway & Auth"]',
                '  Gateway --> RateLimit["Rate Limiter"]',
                '  RateLimit --> Core["Core Application Service"]',
                '  Core --> Cache[("Redis Cache")] & DB[("Primary Database")]',
                '  Core --> Obs["Logging & Health Checks"]',
            ]
    elif domain == "machine_learning":
        if strategy_type == "cost_efficient":
            lines += [
                '  Data["Dataset"] --> Prep["Lightweight Feature Prep"]',
                '  Prep --> Model["Distilled / Linear Baseline"] --> Serve["Batch / CPU Inference"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  Data["Dataset"] --> Val["Schema & Drift Check"]',
                '  Val --> Prep["Feature Pipeline"] --> Train["Fine-Tuned Model + Ensemble"]',
                '  Train --> Eval["Cross-Validation & Calibration"] --> Reg["Model Registry"]',
                '  Reg --> Serve["GPU Inference Cluster"] --> Mon["Shadow Eval & Drift Monitor"]',
            ]
        else:
            lines += [
                '  Ingest["Data Ingestion"] --> Prep["Preprocessing & Validation"]',
                '  Prep --> Train["Model Training"] --> Eval["Offline Evaluation"]',
                '  Eval --> Serve["Inference Service"] --> Monitor["Latency & Drift Monitor"]',
            ]
    elif domain == "audio_processing":
        if strategy_type == "cost_efficient":
            lines += [
                '  Audio["Audio Input"] --> VAD["Energy VAD"] --> ASR["Lightweight ASR (tiny/base)"] --> Out["Transcript"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  Audio["Audio Stream"] --> Denoise["VAD & Noise Suppression"]',
                '  Denoise --> ASR["High-Accuracy ASR"] & Emb["Speaker Embeddings (ECAPA/x-vector)"]',
                '  Emb --> Clust["Spectral / Online Clustering"]',
                '  ASR & Clust --> Align["Word-Speaker Alignment"] --> QA["Overlap & Confidence Check"] --> Out["Speaker-Labelled Output"]',
            ]
        else:
            lines += [
                '  Audio["Audio Input"] --> Pre["VAD & Framing"]',
                '  Pre --> ASR["Speech-to-Text"] & Diar["Speaker Clustering"]',
                '  ASR & Diar --> Align["Transcript Alignment"] --> Out["Speaker-Labelled Output"]',
            ]
    elif domain == "image_understanding":
        if strategy_type == "cost_efficient":
            lines += [
                '  Img["Image Input"] --> Pre["Resize & Compress"] --> OCR["Lightweight OCR / Edge Classifier"] --> Out["JSON Output"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  Img["Image Input"] --> Pre["Normalize & Denoise"]',
                '  Pre --> VLM["Vision-Language Encoder"] & Det["Object / Defect Detector"]',
                '  VLM & Det --> Verify["Cross-Modal Consistency Check"] --> Out["Verified Structured Output"]',
            ]
        else:
            lines += [
                '  Img["Image Input"] --> Pre["Resize & Normalize"] --> Vision["Vision / OCR Model"] --> Verify["Schema Check"] --> Out["Structured Output"]',
            ]
    elif domain == "data_analysis":
        if strategy_type == "cost_efficient":
            lines += [
                '  CSV["CSV Dataset"] --> Prof["Summary Profiling"] --> Trend["Essential Trend Pass"] --> Out["Report"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  CSV["CSV Dataset"] --> Prof["Schema & Null Audit"]',
                '  Prof --> Trends["OLS Trends"] & Anom["Z-Score Anomalies"] & Corr["Pearson Matrix"]',
                '  Trends & Anom & Corr --> Recompute["Independent Recomputation"] --> Out["Verified Charts & Report"]',
            ]
        else:
            lines += [
                '  CSV["CSV Dataset"] --> Prof["Statistical Profiler"] --> Analysis["Trends & Correlations"] --> Verify["Recomputation Check"] --> Out["Report"]',
            ]
    elif domain == "research_paper":
        if strategy_type == "cost_efficient":
            lines += [
                '  PDF["Document"] --> Ext["Text Extraction"] --> BM25["BM25 Retrieval"] --> ExtAn["Extractive Summary"] --> Out["Report"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  PDF["Document"] --> Ext["PDF Extraction + Sectioning"]',
                '  Ext --> Hyb["Hybrid TF-IDF + BM25 Index"]',
                '  Hyb --> BrA["Contributions"] & BrB["Methods"] & BrC["Limitations"]',
                '  BrA & BrB & BrC --> Cross["Cross-Section Reasoner"] --> Ver["Evidence & Agreement Validators"] --> Out["Cited Report"]',
            ]
        else:
            lines += [
                '  PDF["Document"] --> Ext["Text Extraction"] --> Ret["TF-IDF Retrieval"] --> An["Aspect Analysis"] --> Val["Evidence Validator"] --> Out["Report"]',
            ]
    elif domain == "business_planning":
        if strategy_type == "cost_efficient":
            lines += [
                '  Brief["Business Brief"] --> TAM["Core Market & Pricing Outline"] --> Plan["Lean Action Plan"]',
            ]
        elif strategy_type == "high_accuracy":
            lines += [
                '  Brief["Business Brief"] --> Mkt["TAM/SAM & Competitor Audit"] & Fin["Unit Economics & Cashflow"]',
                '  Mkt & Fin --> GTM["Channel & Pricing Strategy"] --> Risk["Sensitivity & Risk Stress-Test"] --> Plan["Executive Plan"]',
            ]
        else:
            lines += [
                '  Brief["Business Brief"] --> Mkt["Market & ICP"] --> Model["Pricing & GTM"] --> Plan["Execution Roadmap"]',
            ]
    else:
        if strategy_type == "cost_efficient":
            lines += ['  Q["Request"] --> Synth["Concise Synthesis"] --> Out["Answer"]']
        elif strategy_type == "high_accuracy":
            lines += ['  Q["Request"] --> Decomp["Constraint Decomposition"] --> Primary["Primary Synthesis"] & Critic["Independent Check"] --> Out["Verified Answer"]']
        else:
            lines += ['  Q["Request"] --> Decomp["Topic Framing"] --> Synth["Balanced Synthesis"] --> Out["Answer"]']
    return "\n".join(lines)


def _solution_workflow_mermaid(
    domain: str,
    complexity: str,
    strategy_type: str,
    custom_steps: list[str] | None = None,
) -> tuple[str, list[str]]:
    """GRAPH 2: Proposed Solution Execution Workflow (how the user's solution actually runs)."""
    if custom_steps and len(custom_steps) >= 3:
        lines = ["flowchart TD"]
        clean_steps = [str(s).strip() for s in custom_steps if str(s).strip()][:8]
        for i, st in enumerate(clean_steps):
            lines.append(f'  w{i}["{_safe_label(st, 56)}"]')
            if i > 0:
                lines.append(f"  w{i - 1} --> w{i}")
        return "\n".join(lines), clean_steps

    # Domain- and strategy-specific runtime workflows (never NeuroRoute's internal pipeline)
    if domain == "audio_processing":
        if strategy_type == "cost_efficient":
            steps = ["Audio Input", "Energy-Based VAD", "Lightweight ASR", "Greedy Speaker Grouping", "Speaker-Labelled Transcript"]
        elif strategy_type == "high_accuracy":
            steps = ["Audio Stream Buffering", "Neural VAD & Denoising", "Parallel: ASR + Speaker Embeddings", "Online Spectral Clustering", "Timestamp Alignment", "Overlap & Confidence Verification", "Speaker-Labelled Output"]
        else:
            steps = ["Audio Buffering", "Voice Activity Detection (VAD)", "Speaker Embeddings & ASR", "Online Clustering", "Speaker-Labelled Output"]
    elif domain == "software_development":
        if strategy_type == "cost_efficient":
            steps = ["API Request", "Input Validation", "Core Handler Logic", "Embedded Storage Read/Write", "Unit Smoke Tests & Deploy"]
        elif strategy_type == "high_accuracy":
            steps = ["Client Request", "Auth & Distributed Rate Limiter", "Parallel: Core Service + Audit Log", "Transactional DB + Cache Sync", "Integration & Load Testing", "Canary Deployment & Alerting"]
        else:
            steps = ["Client Request", "Gateway & Validation", "Core Business Logic", "Database & Cache Layer", "Automated Tests & Deployment"]
    elif domain == "machine_learning":
        if strategy_type == "cost_efficient":
            steps = ["Data Ingestion", "Basic Feature Cleaning", "Lightweight Baseline Training", "Holdout Evaluation", "Batch Inference"]
        elif strategy_type == "high_accuracy":
            steps = ["Data Ingestion & Schema Audit", "Feature Engineering", "Parallel: Model Training + Hyperparameter Search", "Cross-Validation & Calibration", "Model Registry Gate", "Production Serving & Drift Monitoring"]
        else:
            steps = ["Data Ingestion", "Preprocessing & Split", "Model Training", "Validation Metrics", "Model Serving"]
    elif domain == "research_paper":
        if strategy_type == "cost_efficient":
            steps = ["PDF Text Extraction", "Sentence Chunking", "BM25 Keyword Retrieval", "Extractive Aspect Selection", "Structured Summary"]
        elif strategy_type == "high_accuracy":
            steps = ["PDF Extraction & Heading Segmentation", "Hybrid TF-IDF + BM25 Indexing", "Parallel: Contributions + Methods + Limitations", "Cross-Section Consolidation", "Evidence & Agreement Verification", "Cited Research Report"]
        else:
            steps = ["PDF Extraction", "Sentence Chunking", "TF-IDF Retrieval", "Aspect Analysis", "Evidence Verification", "Research Report"]
    elif domain == "data_analysis":
        if strategy_type == "cost_efficient":
            steps = ["CSV Load", "Summary Statistics", "Primary Trend Check", "Structural Check", "Summary Report"]
        elif strategy_type == "high_accuracy":
            steps = ["CSV Load & Type Audit", "Descriptive Profiling", "Parallel: OLS Trends + Z-Score Anomalies + Correlations", "Independent Recomputation", "Chart Generation & Report"]
        else:
            steps = ["CSV Load", "Statistical Profiling", "Trend & Correlation Analysis", "Recomputation Check", "Report & Charts"]
    elif domain == "image_understanding":
        if strategy_type == "cost_efficient":
            steps = ["Image Input", "Resize & Compress", "Lightweight OCR / Classifier", "JSON Output"]
        elif strategy_type == "high_accuracy":
            steps = ["Image Input", "Normalization & Denoising", "Parallel: Vision Encoder + Object/Defect Detector", "Cross-Modal Verification", "Structured Output"]
        else:
            steps = ["Image Input", "Preprocessing", "Vision / OCR Inference", "Schema Check", "Structured Output"]
    elif domain == "business_planning":
        if strategy_type == "cost_efficient":
            steps = ["Business Objectives", "Core ICP & Pricing Outline", "Lean GTM Checklist"]
        elif strategy_type == "high_accuracy":
            steps = ["Market & ICP Inputs", "Parallel: TAM/SAM Sizing + Unit Economics", "GTM & Channel Plan", "Sensitivity & Risk Stress-Test", "Executive Roadmap"]
        else:
            steps = ["Market & Product Brief", "ICP & Pricing Model", "GTM Strategy", "Phased Execution Roadmap"]
    elif domain == "mathematical":
        steps = ["Parse Expression", "AST Whitelisted Evaluation", "Exact Rational Verification", "Verified Numeric Result"]
    else:
        if strategy_type == "cost_efficient":
            steps = ["Query Parsing", "Concise Synthesis", "Direct Answer"]
        elif strategy_type == "high_accuracy":
            steps = ["Query & Constraint Analysis", "Parallel: Primary Synthesis + Independent Fact/Logic Check", "Consolidated Verified Response"]
        else:
            steps = ["Query Framing", "Structured Synthesis", "Clarity & Completeness Check", "Final Response"]

    lines = ["flowchart TD"]
    for i, st in enumerate(steps):
        lines.append(f'  w{i}["{_safe_label(st, 56)}"]')
        if i > 0:
            lines.append(f"  w{i - 1} --> w{i}")
    return "\n".join(lines), steps


def _strategy_spec_mermaid(spec: Any) -> str:
    """GRAPH 3: NeuroRoute Inference Execution Graph (from StrategySpec)."""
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


def _execution_graph_mermaid(g: Any) -> str:
    """GRAPH 4: Actual NeuroRoute Execution Graph (from RuntimeGraph after Execute)."""
    lines = ["flowchart LR"]
    for key, n in g.nodes.items():
        nid = _safe_id(key)
        mode = (n.config or {}).get("_mode_used") or ("llm" if "/" in n.component_id and not n.component_id.startswith("local/") else "tool")
        tag = "LLM" if mode == "llm" else ("Validator" if n.node_type == "validation" else "Tool")
        replan_tag = " · replan" if n.added_by_replan else ""
        lbl = _safe_label(f"{n.name} [{tag} | {n.status}{replan_tag}]", 56)
        if n.node_type in ("validation", "conditional_decision"):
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
            lines.append(f'  {s_id} -- "{cond}" --> {t_id}' if e.active else f'  {s_id} -. "{cond} (skipped)" .-> {t_id}')
        else:
            lines.append(f"  {s_id} --> {t_id}")
    return "\n".join(lines)


def _projected_resources(domain: str, complexity: str, strategy_type: str, spec: Any, metrics: dict[str, Any]) -> dict[str, Any]:
    """Strategy-specific projected solution requirements (strictly separated from Planning & Actuals)."""
    if domain == "mathematical":
        return {
            "applicable": False,
            "reason": "Direct arithmetic evaluation requires no dedicated deployment infrastructure or ongoing token budget.",
            "compute_summary": "Negligible (local CPU)",
            "scenarios": None,
        }
    if domain == "general_knowledge" and complexity == "low" and strategy_type == "cost_efficient":
        return {
            "applicable": False,
            "reason": "Single-turn conceptual query requires no persistent infrastructure.",
            "compute_summary": "Negligible (per-query only)",
            "scenarios": None,
        }

    comp_mult = {"low": 0.6, "medium": 1.0, "high": 1.8}.get(complexity, 1.0)
    strat_mult = {"cost_efficient": 0.55, "balanced": 1.0, "high_accuracy": 2.1}.get(strategy_type, 1.0)
    m = comp_mult * strat_mult

    llm_est = (metrics.get("tokens") or {}).get("llm_input", 0) + (metrics.get("tokens") or {}).get("llm_output", 0)
    runtime_tok_str = (
        f"~{llm_est:,} tokens/task (based on planned LLM nodes)"
        if llm_est > 0
        else "0 runtime LLM tokens (deterministic / non-LLM pipeline)"
    )

    if domain == "audio_processing":
        compute = "2 vCPU, 4 GB RAM (CPU-only)" if strategy_type == "cost_efficient" else ("4 vCPU, 16 GB RAM, 1× T4 GPU" if strategy_type == "balanced" else "8 vCPU, 32 GB RAM, 1× L4/A10G GPU")
        latency = "0.5×–1.0× RTF" if strategy_type == "cost_efficient" else ("0.25×–0.4× RTF" if strategy_type == "balanced" else "0.1×–0.2× RTF (parallel ASR + embeddings)")
        conc = "2–5 streams" if strategy_type == "cost_efficient" else ("5–15 streams" if strategy_type == "balanced" else "15–40 streams")
    elif domain == "machine_learning":
        compute = "2 vCPU, 4 GB RAM" if strategy_type == "cost_efficient" else ("4 vCPU, 16 GB RAM, 1× T4 GPU" if strategy_type == "balanced" else "8 vCPU, 32 GB RAM, 1× A10G/L4 GPU")
        latency = "20–80 ms (CPU baseline)" if strategy_type == "cost_efficient" else ("80–250 ms/req" if strategy_type == "balanced" else "150–450 ms/req (ensemble + calibration)")
        conc = "10–25 req/s" if strategy_type == "cost_efficient" else ("25–60 req/s" if strategy_type == "balanced" else "40–120 req/s")
    elif domain == "software_development":
        compute = "1 vCPU, 1–2 GB RAM, 10 GB SSD" if strategy_type == "cost_efficient" else ("2 vCPU, 4 GB RAM, 20 GB SSD" if strategy_type == "balanced" else "4–8 vCPU (HA replicas), 8–16 GB RAM, 50 GB SSD")
        latency = "40–150 ms p95" if strategy_type == "cost_efficient" else ("25–90 ms p95" if strategy_type == "balanced" else "15–60 ms p95 (replicated)")
        conc = "20–60 concurrent" if strategy_type == "cost_efficient" else ("60–200 concurrent" if strategy_type == "balanced" else "200–600 concurrent")
    else:
        compute = f"{max(1, int(2 * m))} vCPU, {max(1, int(2 * m))} GB RAM, {max(5, int(10 * m))} GB storage"
        latency = f"{round(0.3 * strat_mult, 2)}–{round(1.8 * strat_mult, 2)} s/task"
        conc = f"{max(2, int(10 * strat_mult))}–{max(5, int(30 * strat_mult))} concurrent"

    low_cost = max(0, int(15 * m))
    exp_cost = max(5, int(60 * m))
    high_cost = max(15, int(220 * m))

    return {
        "applicable": True,
        "assumptions": f"Calculated for '{strategy_type}' approach in domain '{domain.replace('_', ' ')}' ({complexity} complexity, {len(spec.nodes)} planned stages).",
        "dev_effort": f"{max(2, int(8 * m))}–{max(6, int(20 * m))} engineering hours",
        "dev_llm_tokens": f"{max(20, int(80 * m))}k–{max(60, int(250 * m))}k tokens (optional dev assistance)",
        "runtime_tokens": runtime_tok_str,
        "compute": compute,
        "compute_summary": compute,
        "latency": latency,
        "concurrency": conc,
        "cost": {"low": f"${low_cost}/mo", "expected": f"${exp_cost}/mo", "high": f"${high_cost}/mo"},
    }


class _ApproachPlan(BaseModel):
    strategy_type: str
    solution_summary: str
    methodology: str
    expected_outcome: str
    architecture_narrative: str
    workflow_steps: list[str] = Field(min_length=2, max_length=8)
    roadmap: list[str] = Field(min_length=2, max_length=7)


class _ThreeApproachBundle(BaseModel):
    approaches: list[_ApproachPlan] = Field(min_length=1, max_length=3)


def _deterministic_approach_content(domain: str, complexity: str, spec: Any, interp: dict[str, Any]) -> dict[str, Any]:
    st = spec.strategy_type
    obj = interp.get("primary_objective") or "Solve the user request"
    if st == "cost_efficient":
        meth = "Minimize LLM calls and infrastructure overhead using lean models or deterministic processing with basic structural validation."
        outcome = "Fast, low-cost deliverable suitable for rapid iteration or budget-constrained workloads."
    elif st == "high_accuracy":
        meth = "Use strongest available models, parallel verification branches, and strict validation gates to maximize completeness and reliability."
        outcome = "High-confidence, thoroughly verified solution with explicit risk and edge-case coverage."
    else:
        meth = "Balance solution quality, latency, and cost using selective pre-analysis, mid-tier models, and standard validation."
        outcome = "Production-ready, well-balanced solution with moderate resource footprint."

    wf_mermaid, wf_steps = _solution_workflow_mermaid(domain, complexity, st)
    arch_mermaid = _architecture_mermaid(domain, complexity, st)
    md = (
        f"### Solution Overview ({spec.name})\n"
        f"- **Objective:** {obj}\n"
        f"- **Methodology:** {meth}\n"
        f"- **Expected Outcome:** {outcome}\n"
        f"- **Planned Components:** {', '.join(f'`{n.component_id}`' for n in spec.nodes)}"
    )
    roadmap = [
        {"step": i + 1, "name": step, "capability": domain, "rationale": f"Stage {i + 1} of the {st.replace('_', ' ')} workflow."}
        for i, step in enumerate(wf_steps)
    ]
    return {
        "solution_markdown": md,
        "methodology": meth,
        "expected_outcome": outcome,
        "architecture_narrative": f"{spec.name} architecture for `{domain}` ({complexity} complexity).",
        "architecture_mermaid": arch_mermaid,
        "workflow_mermaid": wf_mermaid,
        "workflow_steps": wf_steps,
        "roadmap": roadmap,
    }


def build_phase1_proposals_for_batch(
    req_text: str,
    interp: dict[str, Any],
    specs: list[Any],
    metrics_by_idx: list[dict[str, Any]],
    all_specs_summary: list[dict[str, Any]],
    recommendation_reason: str,
) -> list[dict[str, Any]]:
    """Phase 1 (BEFORE Execute): Generate independent proposals, architectures, solution workflows,
    projected resources, and planning consumption for ALL strategies in the batch.
    """
    from app.core.config import settings
    from app.services.providers import llm_service

    att_kinds = [i.get("kind", "") for i in (interp.get("inputs_detected") or [])]
    task_cat = interp.get("task_category") or "general_generation"
    domain = detect_domain(req_text, att_kinds, task_cat)
    complexity = interp.get("complexity") or "medium"
    privacy = (interp.get("constraints") or {}).get("privacy", "standard")

    t0 = time.perf_counter()
    llms = llm_service.usable_llms(privacy)
    planning_mode = "deterministic_fallback"
    planning_model = "neuroroute-local/policy-planner"
    planning_provider = "neuroroute-local"
    plan_in_tok = 0
    plan_out_tok = 0
    plan_calls = 0
    plan_cost: float | None = 0.0
    llm_by_type: dict[str, _ApproachPlan] = {}

    if llms:
        comp = llms[0]
        sys_prompt = (
            "You are NeuroRoute's Phase-1 Solutions Architect. Given a user request and 1-3 strategy types "
            "(balanced, high_accuracy, cost_efficient), design an INDEPENDENT, genuinely distinct solution approach for EACH strategy type. "
            "For each approach return: strategy_type, solution_summary, methodology, expected_outcome, architecture_narrative, "
            "workflow_steps (3-7 concrete domain runtime steps showing how the PROPOSED SOLUTION works, NOT NeuroRoute's pipeline), "
            "and roadmap (3-6 implementation steps). Return JSON matching {\"approaches\": [...]}."
        )
        strat_desc = [{"strategy_type": s.strategy_type, "name": s.name, "nodes": [n.component_id for n in s.nodes]} for s in specs]
        user_prompt = f"Request: {req_text}\nDomain: {domain} | Complexity: {complexity}\nStrategies: {strat_desc}"
        try:
            bundle, results = llm_service.structured_call(comp, sys_prompt, user_prompt, _ThreeApproachBundle, attempts=1, timeout=30)
            res = results[-1]
            planning_mode = "llm"
            planning_model = res.model
            planning_provider = res.provider
            plan_in_tok = sum(r.input_tokens or 0 for r in results)
            plan_out_tok = sum(r.output_tokens or 0 for r in results)
            plan_calls = len(results)
            pin, pout = settings.price_for(res.model)
            plan_cost = round((plan_in_tok * pin + plan_out_tok * pout) / 1e6, 6) if (pin is not None and pout is not None) else None
            llm_by_type = {a.strategy_type: a for a in bundle.approaches}
        except Exception:
            pass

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

    proposals: list[dict[str, Any]] = []
    for sp, m in zip(specs, metrics_by_idx):
        det = _deterministic_approach_content(domain, complexity, sp, interp)
        ai = llm_by_type.get(sp.strategy_type)
        if ai:
            wf_mermaid, wf_steps = _solution_workflow_mermaid(domain, complexity, sp.strategy_type, custom_steps=ai.workflow_steps)
            sol_md = (
                f"### {sp.name} — Proposed Solution\n"
                f"{ai.solution_summary}\n\n"
                f"- **Methodology:** {ai.methodology}\n"
                f"- **Expected Outcome:** {ai.expected_outcome}"
            )
            arch_narr = ai.architecture_narrative
            roadmap = [{"step": i + 1, "name": r, "capability": domain, "rationale": f"{sp.strategy_type} implementation phase"} for i, r in enumerate(ai.roadmap)]
        else:
            wf_mermaid, wf_steps = det["workflow_mermaid"], det["workflow_steps"]
            sol_md = det["solution_markdown"]
            arch_narr = det["architecture_narrative"]
            roadmap = det["roadmap"]

        projected = _projected_resources(domain, complexity, sp.strategy_type, sp, m)
        proposals.append({
            "ready": True,
            "strategy_type": sp.strategy_type,
            "domain": domain,
            "task_category": task_cat,
            "solution_complexity": m.get("complexity", complexity),
            "solution_complexity_detail": f"`{m.get('complexity', complexity)}` ({m.get('stages', len(sp.nodes))} inference stages, {m.get('validation_depth', 'Standard')} validation)",
            "input_understanding": {
                "primary_objective": interp.get("primary_objective") or req_text,
                "expected_output": interp.get("expected_output", "Structured Markdown report"),
                "required_capabilities": interp.get("required_capabilities") or [],
                "constraints": interp.get("constraints") or {},
                "unavailable_capabilities": interp.get("unavailable_capabilities") or [],
                "validation_requirements": interp.get("validation_requirements") or [],
            },
            "proposed_solution_markdown": sol_md,
            "methodology": ai.methodology if ai else det["methodology"],
            "expected_outcome": ai.expected_outcome if ai else det["expected_outcome"],
            "alternatives": all_specs_summary,
            "recommendation_reason": recommendation_reason,
            "architecture_narrative": arch_narr,
            "architecture_mermaid": det["architecture_mermaid"],
            "workflow_mermaid": wf_mermaid,
            "workflow_steps": wf_steps,
            "execution_graph_mermaid": _strategy_spec_mermaid(sp),
            "technologies": [{"node": n.name, "operator": n.operator, "component": n.component_id, "rationale": n.rationale} for n in sp.nodes],
            "roadmap": roadmap,
            "projected_resources": projected,
            "planning_consumption": planning_consumption,
        })
    return proposals


def _actual_analytics(db: Session, ex: Execution) -> dict[str, Any]:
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
            {"provider": t.provider, "model": t.model, "mode": t.processing_mode, "calls": 0, "input_tokens": 0,
             "output_tokens": 0, "token_source": t.token_source or "none", "latency_ms": 0.0, "cost_usd": 0.0, "cost_known": True},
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
    """Phase 2: Wrap the executed output in the Universal Output Contract (Sections A-M) with 3-way resource separation."""
    interp = req_ctx.get("interpretation") or (ex.request.structured_interpretation if ex.request else None) or {}
    req_text = req_ctx.get("text") or (ex.request.original_request if ex.request else "")
    att_kinds = [i.get("kind", "") for i in (interp.get("inputs_detected") or [])]
    task_cat = interp.get("task_category") or "general_generation"
    domain = detect_domain(req_text, att_kinds, task_cat)
    complexity = interp.get("complexity") or "medium"

    alt_strategies = db.scalars(
        select(Strategy).where(Strategy.request_id == ex.request_id, Strategy.generation_batch == ex.strategy.generation_batch).order_by(Strategy.id)
    ).all()

    actual = _actual_analytics(db, ex)
    phase1 = (ex.strategy.comparison_metrics or {}).get("proposal") or {}
    projected = phase1.get("projected_resources") or _projected_resources(domain, complexity, ex.strategy.strategy_type, ex.strategy, ex.strategy.comparison_metrics or {})
    planning_consumption = phase1.get("planning_consumption")
    arch_mermaid = phase1.get("architecture_mermaid") if "architecture_mermaid" in phase1 else _architecture_mermaid(domain, complexity, ex.strategy.strategy_type)
    wf_mermaid, _ = (phase1.get("workflow_mermaid"), None) if phase1.get("workflow_mermaid") else _solution_workflow_mermaid(domain, complexity, ex.strategy.strategy_type)
    exec_mermaid = _execution_graph_mermaid(g)

    base_md = (base_report.get("markdown") or "").strip()
    base_js = dict(base_report.get("json") or {})
    md: list[str] = [f"# {base_js.get('title') or interp.get('primary_objective') or 'NeuroRoute Solution Report'}", ""]

    md += [
        "## A. Input Understanding",
        f"- **Objective:** {interp.get('primary_objective') or req_text}",
        f"- **Detected Domain / Category:** `{domain}` / `{task_cat}`",
        f"- **Complexity:** `{complexity}` ({interp.get('complexity_basis', 'rule-based assessment')})",
        f"- **Expected Output:** {interp.get('expected_output', 'Structured Markdown report')}",
        "",
    ]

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

    md += ["## C. Proposed Solution", "", base_md, ""]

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

    md += ["## E. Recommended Architecture"]
    if arch_mermaid:
        md += ["```mermaid", arch_mermaid, "```", ""]
    else:
        md += ["*Not applicable: this request is direct/single-step and does not require a multi-component system architecture.*", ""]

    md += ["## F. Dynamic Execution Workflow", "```mermaid", wf_mermaid, "```", ""]
    md += ["## G. Visual Execution Graph (NeuroRoute Adaptive Pathway)", "```mermaid", exec_mermaid, "```", ""]

    md += ["## H. Technology, Model and Tool Selection", "| Component | Provider | Mode | Calls |", "|---|---|---|---|"]
    for pm in actual["per_model"]:
        md.append(f"| `{pm['model']}` | `{pm['provider']}` | `{pm['mode']}` | {pm['calls']} |")
    md.append("")

    md += ["## I. Detailed Implementation Roadmap"]
    if domain == "mathematical" or (domain == "general_knowledge" and complexity == "low"):
        md += ["*Not applicable: no multi-phase engineering implementation roadmap is required for this request.*", ""]
    else:
        roadmap = phase1.get("roadmap") or []
        for r in roadmap:
            md.append(f"{r['step']}. **{r['name']}** (`{r.get('capability', domain)}`): {r.get('rationale', '')}")
        md.append("")

    md += ["## J. Projected Resource and Cost Estimation *(Estimated — Solution Target)*"]
    if not projected.get("applicable"):
        md += [f"*Not applicable:* {projected.get('reason', '')}", ""]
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

    rec_reason = (ex.strategy.comparison_metrics or {}).get("recommendation_reason") or f"Executed `{ex.strategy.name}` with confidence `{ex.confidence_state}`."
    md += ["## M. Final Recommendation", rec_reason, ""]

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
    return {**base_report, "markdown": "\n".join(md), "json": base_js}
