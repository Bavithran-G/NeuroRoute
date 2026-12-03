"""Chooses a concrete component for each node, with a recorded reason and fallbacks."""
from __future__ import annotations

from dataclasses import dataclass

from app.services.capabilities.catalog import Component, components, usable

# Deterministic default per operator (always the last-resort fallback).
DETERMINISTIC_DEFAULT = {
    "ingest_input": "local/input-ingest",
    "extract_text": "local/pypdf-extractor",
    "segment_sections": "local/heading-segmenter",
    "chunk_text": "local/sentence-chunker",
    "embed_chunks": "local/tfidf-embedder",
    "classify_sentences": "local/cue-classifier",
    "summarize": "local/textrank-summarizer",
    "analyze_aspects": "local/extractive-analyzer",
    "cross_section_reasoning": "local/cross-section-reasoner",
    "merge": "local/merge",
    "decide": "local/condition-router",
    "validate_evidence": "local/evidence-validator",
    "validate_structure": "local/schema-validator",
    "validate_agreement": "local/agreement-validator",
    "generate_report": "local/report-builder",
    "final_output": "local/final-output",
    "load_dataset": "local/csv-loader",
    "profile_data": "local/stats-engine",
    "analyze_trends": "local/stats-engine",
    "detect_anomalies": "local/stats-engine",
    "analyze_correlations": "local/stats-engine",
    "build_charts": "local/chart-spec-builder",
    "validate_statistics": "local/stats-verifier",
    "compute_math": "local/safe-math",
    "verify_math": "local/math-verifier",
    "generate_text": "local/outline-generator",
}
RETRIEVERS = {"tfidf": "local/tfidf-retriever", "bm25": "local/bm25-retriever", "hybrid": "local/hybrid-retriever"}


@dataclass
class Selection:
    component_id: str
    reason: str
    fallbacks: list[str]
    processing_mode: str  # deterministic | llm


def _llm_candidates(operator: str, privacy: str) -> list[Component]:
    cands = [c for c in components() if c.model_type == "llm" and operator in c.operators and usable(c)]
    if privacy in ("sensitive", "local_only"):
        cands = [c for c in cands if c.privacy == "local"]
    return cands


def select(operator: str, tier: str = "balanced", privacy: str = "standard", force_local: bool = False, budget_zero: bool = False) -> Selection:
    """tier: best | balanced | cheap."""
    default = DETERMINISTIC_DEFAULT[operator]
    llms = [] if force_local else _llm_candidates(operator, privacy)
    if budget_zero:
        llms = [c for c in llms if c.price_in_per_mtok == 0 and c.price_out_per_mtok == 0]
    if llms:
        if tier == "best":
            chosen = max(llms, key=lambda c: c.quality_tier)
            why = f"highest quality tier ({chosen.quality_tier}) among usable language models"
        elif tier == "cheap":
            chosen = min(llms, key=lambda c: ((c.price_in_per_mtok or 1e9) + (c.price_out_per_mtok or 1e9), c.quality_tier))
            why = "lowest configured price among usable language models"
        else:
            ranked = sorted(llms, key=lambda c: c.quality_tier)
            chosen = ranked[len(ranked) // 2]
            why = "mid-tier language model balancing quality and cost"
        fallbacks = [c.id for c in llms if c.id != chosen.id][:2] + [default]
        return Selection(chosen.id, why + "; deterministic component kept as fallback", fallbacks, "llm")
    reason = "deterministic local component"
    if operator in ("analyze_aspects", "summarize", "generate_text", "cross_section_reasoning"):
        if force_local:
            reason = "deterministic local component (strategy keeps all processing local)"
        elif privacy in ("sensitive", "local_only"):
            reason = "deterministic local component (privacy constraint excludes cloud models; no local LLM configured)"
        else:
            reason = "deterministic local component (no language model is configured)"
    fallbacks = []
    if operator == "extract_text":
        fallbacks = ["local/pdfium-extractor", "local/raw-text-decoder"]
    return Selection(default, reason, fallbacks, "deterministic")


def retriever(method: str) -> Selection:
    comp = RETRIEVERS[method]
    alt = [v for k, v in RETRIEVERS.items() if k != method]
    return Selection(comp, f"{method} retrieval chosen by strategy policy", alt, "deterministic")
