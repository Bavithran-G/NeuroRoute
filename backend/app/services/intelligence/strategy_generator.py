"""Strategy Generation Engine.

Strategies are *composed* from the task interpretation, not picked from a list
of stored graphs. Each methodology policy (balanced / high-accuracy /
cost-efficient / local-only) is a set of composition rules; the actual nodes,
branches and parallelism depend on:

* the task category and detected aspects (one parallel branch per aspect),
* the attachment types (PDF vs text vs CSV),
* the requested output format and validation needs,
* privacy / budget constraints and which components are actually usable.

Graphs that come out structurally identical are de-duplicated, and when only
one viable strategy exists the engine says why instead of inventing variants.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel

from app.schemas.core import EdgeSpec, NodeSpec, StrategySpec, TaskInterpretation
from app.services.capabilities.catalog import components, usable
from app.services.intelligence import model_selector as ms
from app.services.orchestration.graph import GraphValidationError, validate_spec
from app.services.providers import llm_service

DOC_CATEGORIES = {"document_analysis", "research_report", "summarization", "information_extraction", "comparison", "general_generation"}


@dataclass
class Builder:
    nodes: list[NodeSpec] = field(default_factory=list)
    edges: list[EdgeSpec] = field(default_factory=list)

    def add(self, key, node_type, name, operator, sel: ms.Selection, description, rationale, config=None, inputs=None, outputs=None, deps=()):
        cfg = dict(config or {})
        cfg.update(selection_reason=sel.reason, fallbacks=sel.fallbacks, processing_mode=sel.processing_mode)
        self.nodes.append(NodeSpec(key=key, node_type=node_type, name=name, operator=operator, component_id=sel.component_id,
                                   description=description, rationale=rationale, config=cfg, inputs=inputs or [], outputs=outputs or []))
        for d in deps:
            self.edge(d, key)
        return key

    def edge(self, src, tgt, dependency_type="data", condition=None):
        self.edges.append(EdgeSpec(source=src, target=tgt, dependency_type=dependency_type, condition=condition))


@dataclass
class Policy:
    type: str
    name: str
    tier: str
    retrieval: str | None
    top_k: int
    chunk_words: int
    segmentation: bool
    parallel_aspects: bool
    prefilter: bool
    validation: list[str]
    max_replans: int
    retries: int
    force_local: bool = False
    independent_check: bool = False
    threshold: float = 0.75


POLICIES = {
    "balanced": Policy("balanced", "Balanced Analysis", "balanced", "tfidf", 5, 120, False, False, False, ["evidence"], 1, 1, threshold=0.75),
    "high_accuracy": Policy("high_accuracy", "High-Accuracy Analysis", "best", "hybrid", 8, 100, True, True, False, ["evidence", "agreement"], 2, 2, independent_check=True, threshold=0.85),
    "cost_efficient": Policy("cost_efficient", "Cost-Efficient Analysis", "cheap", "bm25", 3, 200, False, False, True, ["structure"], 1, 0, threshold=0.6),
    "local_private": Policy("local_private", "Local-Only Private Analysis", "balanced", "tfidf", 5, 120, False, False, False, ["evidence"], 1, 1, force_local=True, threshold=0.75),
}


def _sel(op, pol: Policy, interp: TaskInterpretation):
    privacy = interp.constraints.get("privacy", "standard")
    budget_zero = interp.constraints.get("max_budget_usd") == 0
    return ms.select(op, pol.tier, privacy, force_local=pol.force_local, budget_zero=budget_zero)


def _doc_strategy(interp: TaskInterpretation, pol: Policy) -> StrategySpec:
    b = Builder()
    S = lambda op: _sel(op, pol, interp)  # noqa: E731
    aspects = list(interp.aspects) or ["summary", "contributions"]
    analysis_aspects = [a for a in aspects if a != "summary"]
    wants_summary = "summary" in aspects
    kinds = {i["kind"] for i in interp.inputs_detected}
    retry = {"max_retries": pol.retries}
    min_f = 1 if interp.task_category == "information_extraction" else 2

    b.add("input", "input", "Request Input", "ingest_input", S("ingest_input"), "Captures request text, attachments and constraints.",
          "Entry point of every strategy.", outputs=["request", "documents"])
    ext_sel = S("extract_text")
    if "pdf" not in kinds:  # text/markdown files go straight to the decoder
        ext_sel = ms.Selection("local/raw-text-decoder", "attachments are plain text; byte decoding is sufficient", [], "deterministic")
    b.add("extract", "document_extraction", "Document Extraction", "extract_text", ext_sel,
          "Extracts plain text from attached documents.", "Analysis operates on text.", config=retry, inputs=["documents"], outputs=["doc_text", "doc_meta"], deps=["input"])

    if pol.segmentation:
        b.add("segment", "data_transformation", "Section Segmentation", "segment_sections", S("segment_sections"),
              "Detects paper sections (Abstract, Methods, Limitations ...).", "Section-aware analysis improves precision on structured papers.",
              inputs=["doc_text"], outputs=["sections"], deps=["extract"])
        b.add("structure_gate", "conditional_decision", "Structure Detected?", "decide", S("decide"),
              "Routes to section-aware chunking when at least 3 sections are found, else fixed-window chunking.",
              "Unstructured documents gain nothing from section-aware chunking.",
              config={"field": "sections", "test": "len_gte", "value": 3, "if_true": "sectioned", "if_false": "flat"},
              inputs=["sections"], outputs=["branch"], deps=["segment"])
        b.add("chunk_sections", "data_transformation", "Section-Aware Chunking", "chunk_text", S("chunk_text"),
              "Chunks each section separately, keeping section labels.", "Keeps evidence attributable to sections.",
              config={"max_words": pol.chunk_words, "by_section": True}, inputs=["doc_text"], outputs=["chunks"])
        b.add("chunk_flat", "data_transformation", "Fixed-Window Chunking", "chunk_text", S("chunk_text"),
              "Sentence-window chunks over the whole document.", "Fallback when no structure is detected.",
              config={"max_words": pol.chunk_words, "by_section": False}, inputs=["doc_text"], outputs=["chunks"])
        b.edge("structure_gate", "chunk_sections", "conditional", "sectioned")
        b.edge("structure_gate", "chunk_flat", "conditional", "flat")
        chunk_keys = ["chunk_sections", "chunk_flat"]
    else:
        b.add("chunk", "data_transformation", "Chunking", "chunk_text", S("chunk_text"),
              f"Sentence-window chunks of ~{pol.chunk_words} words.", "Retrieval needs passage-sized units.",
              config={"max_words": pol.chunk_words, "by_section": False}, inputs=["doc_text"], outputs=["chunks"], deps=["extract"])
        chunk_keys = ["chunk"]

    upstream_of_retrieval = chunk_keys
    if pol.retrieval in ("tfidf", "hybrid"):
        b.add("embed", "embedding_generation", "Embedding Index (TF-IDF)", "embed_chunks", S("embed_chunks"),
              "Builds lexical TF-IDF vectors for every chunk.", "Enables similarity retrieval.",
              config={"join": "any"}, inputs=["chunks"], outputs=["embedding"], deps=chunk_keys)
        upstream_of_retrieval = ["embed"]
    if pol.prefilter:
        b.add("classify", "task_classification", "Lightweight Sentence Classification", "classify_sentences", S("classify_sentences"),
              "Labels sentences by role (contribution, limitation, ...) with a cue lexicon.", "Lets retrieval target only relevant chunks at low cost.",
              config={"aspects": analysis_aspects}, inputs=["chunks"], outputs=["sentence_labels"], deps=chunk_keys)
        upstream_of_retrieval = ["classify"]

    analysis_tail: list[str] = []
    if pol.parallel_aspects and len(analysis_aspects) > 1:
        for a in analysis_aspects:
            rk, ak = f"retrieve_{a}".replace(":", "_").replace(" ", "_"), f"analyze_{a}".replace(":", "_").replace(" ", "_")
            b.add(rk, "retrieval", f"Retrieve: {a.replace('_', ' ')}", "retrieve_evidence", ms.retriever(pol.retrieval),
                  f"{pol.retrieval} retrieval of top-{pol.top_k} passages for '{a}'.", f"Dedicated evidence for '{a}'.",
                  config={"aspects": [a], "top_k": pol.top_k, "method": pol.retrieval, **retry}, inputs=["chunks"], outputs=["evidence"], deps=upstream_of_retrieval)
            b.add(ak, "model_inference", f"Analyse: {a.replace('_', ' ')}", "analyze_aspects", S("analyze_aspects"),
                  f"Identifies {a.replace('_', ' ')} from retrieved evidence.", "Parallel per-aspect analysis isolates each question.",
                  config={"aspects": [a], "max_findings": 6, **retry}, inputs=["evidence"], outputs=["findings"], deps=[rk])
            analysis_tail.append(ak)
        b.add("merge", "merge", "Merge Aspect Findings", "merge", S("merge"), "Combines findings from parallel branches.", "Parallel branches must be joined.",
              inputs=["findings"], outputs=["findings"], deps=analysis_tail)
        b.add("cross_reason", "model_inference", "Cross-Section Reasoning", "cross_section_reasoning", S("cross_section_reasoning"),
              "De-duplicates findings and links them across sections.", "Detects overlap and contradictions between aspects.",
              inputs=["findings"], outputs=["findings"], deps=["merge"])
        primary = "cross_reason"
    elif analysis_aspects:
        b.add("retrieve", "retrieval", "Evidence Retrieval", "retrieve_evidence", ms.retriever(pol.retrieval),
              f"{pol.retrieval} retrieval of top-{pol.top_k} passages per aspect" + (" (restricted to cue-labelled chunks)" if pol.prefilter else "") + ".",
              "Grounds the analysis in specific passages.",
              config={"aspects": analysis_aspects, "top_k": pol.top_k, "method": pol.retrieval, "prefilter": pol.prefilter, **retry},
              inputs=["chunks"], outputs=["evidence"], deps=upstream_of_retrieval)
        b.add("analyze", "model_inference", "Aspect Analysis", "analyze_aspects", S("analyze_aspects"),
              f"Identifies {', '.join(a.replace('_', ' ') for a in analysis_aspects)} from the evidence.", "Core analytical step.",
              config={"aspects": analysis_aspects, "max_findings": 5 if pol.type != "cost_efficient" else 4, **retry},
              inputs=["evidence"], outputs=["findings"], deps=["retrieve"])
        primary = "analyze"
    else:
        primary = None

    tail = [primary] if primary else []
    if wants_summary:
        b.add("summarize", "model_inference", "Summarisation", "summarize", S("summarize"),
              "Produces a concise overview of the document.", "The request asks for a summary.",
              config={"sentences": 6 if pol.type == "high_accuracy" else 4 if pol.type == "balanced" else 3,
                      "source": "evidence" if pol.type == "cost_efficient" and primary else "chunks", **retry},
              inputs=["chunks"], outputs=["summary"], deps=(["retrieve"] if pol.type == "cost_efficient" and primary else chunk_keys if len(chunk_keys) == 1 else ["embed"]))
        tail.append("summarize")

    validators: list[str] = []
    if primary:
        if "evidence" in pol.validation:
            b.add("validate_evidence", "validation", "Evidence Validation", "validate_evidence", S("validate_evidence"),
                  f"Checks each claim against its cited passage and that every aspect has ≥{min_f} supported finding(s) (pass ≥ {pol.threshold:.2f}).",
                  "Unsupported or missing findings trigger adaptive recovery.",
                  config={"threshold": pol.threshold, "min_findings": min_f, "required_aspects": analysis_aspects, "max_replans": pol.max_replans},
                  inputs=["findings", "chunks"], outputs=["validation"], deps=[primary])
            validators.append("validate_evidence")
        if "structure" in pol.validation:
            b.add("validate_structure", "validation", "Structured Output Validation", "validate_structure", S("validate_structure"),
                  "Validates findings against the output schema and minimum counts per aspect.", "Cheap guard against empty or malformed output.",
                  config={"threshold": pol.threshold, "min_findings": min_f, "required_aspects": analysis_aspects, "max_replans": pol.max_replans},
                  inputs=["findings"], outputs=["validation"], deps=[primary])
            validators.append("validate_structure")
        if pol.independent_check:
            b.add("independent_retrieve", "retrieval", "Independent Retrieval (BM25)", "retrieve_evidence", ms.retriever("bm25"),
                  "A second, independent retrieval path for cross-checking.", "Agreement between independent paths raises confidence.",
                  config={"aspects": analysis_aspects, "top_k": pol.top_k, "method": "bm25"}, inputs=["chunks"], outputs=["evidence"], deps=["embed"])
            b.add("independent_analyze", "model_inference", "Independent Analysis", "analyze_aspects", S("analyze_aspects"),
                  "Re-derives findings from the independent evidence.", "Provides the comparison baseline.",
                  config={"aspects": analysis_aspects, "max_findings": 6, "output_key": "independent_findings"},
                  inputs=["evidence"], outputs=["independent_findings"], deps=["independent_retrieve"])
            b.add("validate_agreement", "validation", "Independent Validation", "validate_agreement", S("validate_agreement"),
                  "Measures agreement between primary and independent findings (passage overlap).", "Low agreement flags findings that depend on one retrieval path.",
                  config={"threshold": 0.3, "primary": primary, "independent": "independent_analyze"},
                  inputs=["findings", "independent_findings"], outputs=["validation"], deps=[primary, "independent_analyze"])
            validators.append("validate_agreement")

    report_deps = validators + [t for t in tail if t not in (primary,)] if validators else tail
    b.add("report", "tool_execution", "Report Generation", "generate_report", S("generate_report"),
          f"Assembles a {interp.output_format} report with evidence citations and validation status.", "Produces the deliverable.",
          config={"format": interp.output_format, "title": interp.primary_objective}, inputs=[], outputs=["report"], deps=report_deps)
    b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.",
          inputs=["report"], outputs=["result"], deps=["report"])

    desc = {
        "balanced": "Single retrieval pass over TF-IDF vectors, one consolidated analysis and evidence validation.",
        "high_accuracy": f"Section-aware routing, {len(analysis_aspects)} parallel per-aspect branches with hybrid retrieval, cross-section reasoning, evidence validation plus an independent retrieval/analysis path for agreement checking.",
        "cost_efficient": "Cue-lexicon prefilter, narrow BM25 retrieval (no embedding index), compact analysis and schema-level validation only.",
        "local_private": "Same flow as balanced but every component runs locally; no data leaves the server.",
    }[pol.type]
    return StrategySpec(name=pol.name, strategy_type=pol.type, description=desc, objective=interp.primary_objective,
                        nodes=b.nodes, edges=b.edges, policy=pol.__dict__)


def _data_strategy(interp: TaskInterpretation, pol: Policy) -> StrategySpec:
    b = Builder()
    S = lambda op: _sel(op, pol, interp)  # noqa: E731
    aspects = interp.aspects
    b.add("input", "input", "Request Input", "ingest_input", S("ingest_input"), "Captures request and dataset.", "Entry point.", outputs=["request", "datasets"])
    b.add("load", "document_extraction", "Dataset Loading", "load_dataset", S("load_dataset"), "Parses the CSV with pandas.", "Analysis needs typed columns.",
          config={"max_retries": pol.retries}, inputs=["datasets"], outputs=["dataset"], deps=["input"])
    b.add("profile", "tool_execution", "Statistical Profiling", "profile_data", S("profile_data"), "Column types, missing values, descriptive statistics.", "Baseline for every analysis.",
          inputs=["dataset"], outputs=["profile"], deps=["load"])
    branch = []
    ops = {"trends": ("analyze_trends", "Trend Analysis (OLS)", "Least-squares slope per numeric column."),
           "anomalies": ("detect_anomalies", "Anomaly Detection (z-score)", "Flags |z| > 3 observations."),
           "correlations": ("analyze_correlations", "Correlation Analysis", "Pearson correlation matrix; strongest pairs.")}
    wanted = [a for a in ("trends", "anomalies", "correlations") if a in aspects]
    if pol.type == "high_accuracy":
        wanted = ["trends", "anomalies", "correlations"]
    elif pol.type == "cost_efficient":
        wanted = [a for a in wanted if a == "trends"] or (["trends"] if "trends" in aspects else [])
    for a in wanted:
        op, name, d = ops[a]
        b.add(a, "tool_execution", name, op, S(op), d, f"{'Requested' if a in aspects else 'Added for rigour'}: {a}.", inputs=["dataset", "profile"], outputs=[a], deps=["profile"])
        branch.append(a)
    if "visualizations" in aspects:
        b.add("charts", "tool_execution", "Visualisation Specs", "build_charts", S("build_charts"), "Builds chart specifications from computed statistics.", "Requested visualisations.",
              config={"max_charts": 4 if pol.type == "high_accuracy" else 2}, inputs=["dataset", "profile"], outputs=["charts"], deps=["profile"] + [x for x in branch if x == "trends"])
        branch.append("charts")
    tail = branch or ["profile"]
    if len(branch) > 1:
        b.add("merge", "merge", "Merge Analyses", "merge", S("merge"), "Joins parallel analyses.", "Parallel branches must be joined.", deps=branch)
        tail = ["merge"]
    if pol.type == "cost_efficient":
        b.add("validate", "validation", "Structured Output Validation", "validate_structure", S("validate_structure"), "Checks that required analyses produced output.", "Low-cost guard.",
              config={"required_aspects": [], "required_keys": ["profile"] + wanted, "min_findings": 0, "threshold": 0.5}, inputs=["profile"], outputs=["validation"], deps=tail)
    else:
        b.add("validate", "validation", "Statistics Verification", "validate_statistics", S("validate_statistics"),
              "Independently recomputes means, slopes and correlations and compares them.", "Catches computation errors before reporting.",
              config={"tolerance": 1e-6, "full": pol.type == "high_accuracy"}, inputs=["dataset", "profile"], outputs=["validation"], deps=tail)
    b.add("report", "tool_execution", "Report Generation", "generate_report", S("generate_report"), "Assembles the analysis report.", "Produces the deliverable.",
          config={"format": interp.output_format, "title": interp.primary_objective}, outputs=["report"], deps=["validate"])
    b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.", inputs=["report"], outputs=["result"], deps=["report"])
    desc = {"balanced": "Profiling plus the requested analyses, with recomputation-based verification.",
            "high_accuracy": "Runs trends, anomalies and correlations in parallel regardless of request, then fully re-verifies statistics.",
            "cost_efficient": "Profiling and only the essential trend analysis, with structural validation only."}[pol.type]
    return StrategySpec(name=pol.name.replace("Analysis", "Data Analysis"), strategy_type=pol.type, description=desc, objective=interp.primary_objective, nodes=b.nodes, edges=b.edges, policy=pol.__dict__)


def _math_strategy(interp: TaskInterpretation) -> StrategySpec:
    pol = POLICIES["balanced"]
    b = Builder()
    S = lambda op: _sel(op, pol, interp)  # noqa: E731
    b.add("input", "input", "Request Input", "ingest_input", S("ingest_input"), "Captures the request.", "Entry point.", outputs=["request"])
    b.add("compute", "tool_execution", "Safe Computation", "compute_math", S("compute_math"), "Evaluates the expression with a whitelisted AST evaluator.", "No eval(); only arithmetic nodes are allowed.", inputs=["request"], outputs=["math"], deps=["input"])
    b.add("verify", "validation", "Exact Re-computation", "verify_math", S("verify_math"), "Recomputes with exact rational arithmetic.", "Detects floating-point error.", inputs=["math"], outputs=["validation"], deps=["compute"])
    b.add("report", "tool_execution", "Result", "generate_report", S("generate_report"), "Formats the verified value.", "Deliverable.", config={"format": interp.output_format, "title": interp.primary_objective}, outputs=["report"], deps=["verify"])
    b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.", inputs=["report"], outputs=["result"], deps=["report"])
    return StrategySpec(name="Exact Computation", strategy_type="exact", description="Deterministic evaluation with exact verification.", objective=interp.primary_objective, nodes=b.nodes, edges=b.edges, policy={"type": "exact"})


def _generation_strategy(interp: TaskInterpretation, pol: Policy) -> StrategySpec:
    b = Builder()
    S = lambda op: _sel(op, pol, interp)  # noqa: E731
    b.add("input", "input", "Request Input", "ingest_input", S("ingest_input"), "Captures the request.", "Entry point.", outputs=["request"])
    sel = S("generate_text")

    if pol.type == "cost_efficient":
        max_tok = 750
        b.add(
            "generate", "model_inference", "Lean Content Generation", "generate_text", sel,
            "Generates a concise solution using the lowest-cost eligible model." if sel.processing_mode == "llm"
            else "Deterministic outline from request terms (cost-efficient local fallback).",
            "Minimizes token budget and latency with zero retries.",
            config={"max_retries": 0, "max_tokens": max_tok}, inputs=["request"], outputs=["draft"], deps=["input"],
        )
        b.add(
            "validate", "validation", "Basic Structure Check", "validate_structure", S("validate_structure"),
            "Verifies non-empty output structure.", "Lightweight guard with minimal overhead.",
            config={"required_keys": ["draft"], "required_aspects": [], "min_findings": 0, "threshold": 0.5},
            outputs=["validation"], deps=["generate"],
        )
        b.add("report", "tool_execution", "Deliverable", "generate_report", S("generate_report"), "Formats the output.", "Deliverable.",
              config={"format": interp.output_format, "title": interp.primary_objective}, outputs=["report"], deps=["validate"])
        b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.",
              inputs=["report"], outputs=["result"], deps=["report"])
        desc = "Minimizes cost and latency with a lightweight model tier, 0 retries, and basic structural validation."

    elif pol.type == "high_accuracy":
        max_tok = 1800
        b.add(
            "analyze_reqs", "task_classification", "Requirements Decomposition", "classify_sentences", S("classify_sentences"),
            "Extracts key constraints and requirement cues before synthesis.",
            "Improves completeness by grounding generation on decomposed cues.",
            inputs=["request"], outputs=["sentence_labels"], deps=["input"],
        )
        b.add(
            "generate", "model_inference", "Primary Solution Synthesis", "generate_text", sel,
            "Generates the full solution with the highest-tier model." if sel.processing_mode == "llm"
            else "Deterministic scaffold from decomposed terms (no LLM configured).",
            "Uses strongest available model tier with up to 2 retries.",
            config={"max_retries": pol.retries, "max_tokens": max_tok}, inputs=["request"], outputs=["draft"], deps=["input", "analyze_reqs"],
        )
        if interp.complexity != "low":
            rev_sel = _sel("generate_text", POLICIES["balanced"], interp)
            b.add(
                "independent_review", "model_inference", "Independent Verification Pass", "generate_text", rev_sel,
                "Independently reviews assumptions, edge cases, and failure modes.",
                "Parallel second-opinion pass reduces blind spots.",
                config={"max_retries": 1, "max_tokens": 900, "role": "critic_review"},
                inputs=["request"], outputs=["review_draft"], deps=["input", "analyze_reqs"],
            )
            b.add(
                "merge", "data_transformation", "Consolidate & Cross-Check", "merge", S("merge"),
                "Merges primary synthesis and independent verification.", "Combines parallel branches.",
                inputs=["draft", "review_draft"], outputs=["draft"], deps=["generate", "independent_review"],
            )
            val_dep = ["merge"]
        else:
            val_dep = ["generate"]
        b.add(
            "validate", "validation", "Deep Structure & Completeness Check", "validate_structure", S("validate_structure"),
            "Strictly validates required deliverables and structural completeness.", "High-threshold verification gate.",
            config={"required_keys": ["draft"], "required_aspects": [], "min_findings": 0, "threshold": 0.85},
            outputs=["validation"], deps=val_dep,
        )
        b.add("report", "tool_execution", "Deliverable", "generate_report", S("generate_report"), "Formats the verified output.", "Deliverable.",
              config={"format": interp.output_format, "title": interp.primary_objective}, outputs=["report"], deps=["validate"])
        b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.",
              inputs=["report"], outputs=["result"], deps=["report"])
        desc = "Maximizes completeness with requirement decomposition, strongest model tier, parallel independent verification, and strict validation."

    else:  # balanced
        max_tok = 1300
        b.add(
            "analyze_reqs", "task_classification", "Requirement Cue Extraction", "classify_sentences", S("classify_sentences"),
            "Identifies key requirement cues from the request.", "Selective pre-analysis without extra LLM calls.",
            inputs=["request"], outputs=["sentence_labels"], deps=["input"],
        )
        b.add(
            "generate", "model_inference", "Balanced Solution Generation", "generate_text", sel,
            "Generates a balanced solution using mid-tier model." if sel.processing_mode == "llm"
            else "Deterministic outline from request terms (balanced local fallback).",
            "Balances quality, latency, and cost with 1 retry.",
            config={"max_retries": pol.retries, "max_tokens": max_tok}, inputs=["request"], outputs=["draft"], deps=["input", "analyze_reqs"],
        )
        b.add(
            "validate", "validation", "Selective Structure Validation", "validate_structure", S("validate_structure"),
            "Checks deliverable structure and key sections.", "Standard verification checkpoint.",
            config={"required_keys": ["draft"], "required_aspects": [], "min_findings": 0, "threshold": 0.7},
            outputs=["validation"], deps=["generate"],
        )
        b.add("report", "tool_execution", "Deliverable", "generate_report", S("generate_report"), "Formats the output.", "Deliverable.",
              config={"format": interp.output_format, "title": interp.primary_objective}, outputs=["report"], deps=["validate"])
        b.add("output", "final_output", "Final Output", "final_output", S("final_output"), "Publishes the result.", "Terminal node.",
              inputs=["report"], outputs=["result"], deps=["report"])
        desc = "Balances quality, latency, and cost with selective cue extraction, mid-tier generation, and standard validation."

    return StrategySpec(
        name=pol.name.replace("Analysis", "Generation"),
        strategy_type=pol.type,
        description=desc,
        objective=interp.primary_objective,
        nodes=b.nodes,
        edges=b.edges,
        policy=pol.__dict__,
    )


def signature(spec: StrategySpec) -> tuple:
    return (
        tuple(sorted(
            (n.key, n.operator, n.component_id, str(sorted((k, str(v)) for k, v in n.config.items() if k in ("top_k", "method", "max_words", "aspects", "max_tokens", "max_retries", "threshold"))))
            for n in spec.nodes
        )),
        len(spec.edges),
    )


class _LLMStrategyBundle(BaseModel):
    strategies: list[StrategySpec]


def _llm_compose(interp: TaskInterpretation, fallback_specs: list[StrategySpec]) -> tuple[list[StrategySpec], str] | None:
    privacy = interp.constraints.get("privacy", "standard")
    llms = llm_service.usable_llms(privacy)
    if not llms:
        return None
    comp = llms[0]
    usable_comps = [
        {"id": c.id, "operator": op, "type": c.model_type, "privacy": c.privacy, "tier": c.quality_tier}
        for c in components() if usable(c)
        for op in c.operators
    ]
    sys_prompt = (
        "You are NeuroRoute's strategy architect. Given a TaskInterpretation and the genuinely available "
        "components/operators, propose 2-3 genuinely different execution DAG strategies (e.g. balanced, "
        "high_accuracy, cost_efficient). Every node must use a valid operator and component_id from the "
        "registry, start with a single 'input' node (ingest_input) and end with 'output' (final_output), "
        "and be acyclic. Return JSON matching {\"strategies\": [...]}."
    )
    user_prompt = (
        f"TaskInterpretation: {interp.model_dump_json()}\n"
        f"Usable registry pairs (sample): {usable_comps[:45]}\n"
        f"Reference valid strategies you may adapt or redesign: {[s.model_dump() for s in fallback_specs[:2]]}"
    )
    try:
        bundle, results = llm_service.structured_call(comp, sys_prompt, user_prompt, _LLMStrategyBundle, attempts=1, timeout=25)
        valid: list[StrategySpec] = []
        seen = set()
        for spec in bundle.strategies:
            try:
                validate_spec(spec)
            except GraphValidationError:
                continue
            sig = signature(spec)
            if sig not in seen:
                seen.add(sig)
                valid.append(spec)
        if len(valid) >= 2:
            used = results[-1]
            return valid[:3], f"Strategies composed with {used.provider}/{used.model} and validated against the component registry."
    except Exception:
        return None
    return None


def generate(interp: TaskInterpretation) -> tuple[list[StrategySpec], list[str]]:
    """Returns (strategies, notes). Raises ValueError when the request is blocked."""
    if interp.blocking_issues:
        raise ValueError("; ".join(interp.blocking_issues))
    notes: list[str] = []
    cat = interp.task_category
    has_doc = any(i["kind"] in ("pdf", "text") for i in interp.inputs_detected)
    if cat == "mathematical_computation":
        notes.append("Only one viable strategy: exact arithmetic has a single correct method; alternatives would differ only cosmetically.")
        return [_math_strategy(interp)], notes
    if cat == "data_analysis":
        cands = [_data_strategy(interp, POLICIES[p]) for p in ("balanced", "high_accuracy", "cost_efficient")]
    elif cat in DOC_CATEGORIES and has_doc:
        order = ["balanced", "high_accuracy", "cost_efficient", "local_private"]
        cands = [_doc_strategy(interp, POLICIES[p]) for p in order]
    else:
        cands = [_generation_strategy(interp, POLICIES[p]) for p in ("balanced", "high_accuracy", "cost_efficient")]

    unique, seen = [], {}
    for s in cands:
        sig = signature(s)
        if sig in seen:
            notes.append(f"'{s.name}' was dropped: with the components available it is identical to '{seen[sig]}'.")
            continue
        seen[sig] = s.name
        unique.append(s)

    llm_out = _llm_compose(interp, unique)
    if llm_out:
        llm_specs, llm_note = llm_out
        notes.insert(0, llm_note)
        return llm_specs, notes

    if len(unique) == 1 and cat not in ("mathematical_computation",):
        notes.append("Only one viable strategy: no language model is configured, so every policy resolves to the same deterministic components "
                     "for this request type. Configure a provider in .env to unlock alternatives.")
    return unique[:3], notes
