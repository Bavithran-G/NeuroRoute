"""Rule-based task classifier.

Scores each category from weighted keyword cues and attachment types. The
returned scores are rule-match scores (normalised), *not* model probabilities,
and are labelled as such everywhere they appear.
"""
from __future__ import annotations

import re

CATEGORY_CUES: dict[str, dict[str, float]] = {
    "document_analysis": {"paper": 3, "document": 2, "article": 2, "analyze": 1.5, "analyse": 1.5, "limitations": 2,
                          "contributions": 2, "manuscript": 2.5, "pdf": 2, "study": 1, "critique": 2, "review this": 2},
    "research_report": {"research": 2, "report": 2, "multiple sources": 3, "sources": 1.5, "literature": 2.5,
                        "structured report": 2.5, "investigate": 1.5, "technical report": 2.5},
    "information_extraction": {"extract": 3, "fields": 2, "entities": 2.5, "names": 1, "dates": 1.5, "amounts": 1.5,
                               "parse": 1.5, "pull out": 2, "invoice": 2, "table of": 1},
    "data_analysis": {"dataset": 3, "data": 1.5, "csv": 3, "trend": 2.5, "trends": 2.5, "visualiz": 2.5, "chart": 2,
                      "plot": 2, "correlation": 2.5, "statistics": 2, "outlier": 2, "anomal": 2, "column": 1.5},
    "comparison": {"compare": 3, "comparison": 3, "versus": 2.5, " vs ": 2.5, "trade-off": 2, "tradeoff": 2,
                   "approaches": 1.5, "alternatives": 1.5, "pros and cons": 2.5},
    "summarization": {"summarize": 3, "summarise": 3, "summary": 2.5, "tl;dr": 3, "overview": 1.5, "condense": 2.5, "key points": 2},
    "mathematical_computation": {"calculate": 3, "compute": 2.5, "evaluate": 1.0, "sum of": 2, "what is": 0.5,
                                 "percent": 1.5, "sqrt": 2.5, "equation": 1.5},
    "general_generation": {"write": 2, "draft": 2, "generate": 1.5, "explain": 1.5, "describe": 1.2, "create": 1, "brainstorm": 2,
                           "design": 2.5, "propose": 2.5, "architecture": 2.0, "solution": 1.5, "system": 1.5},
}
ARITH_RE = re.compile(r"(?:\d+(?:\.\d+)?\s*[-+*/^%]\s*)+\d+(?:\.\d+)?")


def classify(text: str, attachment_kinds: list[str], extraction_fields: list[str] | None = None) -> tuple[str, dict[str, float], str]:
    low = f" {text.lower()} "
    raw = {cat: sum(w for cue, w in cues.items() if cue in low) for cat, cues in CATEGORY_CUES.items()}
    basis = ["keyword cues"]
    if "pdf" in attachment_kinds or "text" in attachment_kinds:
        raw["document_analysis"] += 2.5
        raw["information_extraction"] += 0.5
        raw["summarization"] += 0.5
        basis.append("document attachment")
    if "csv" in attachment_kinds:
        raw["data_analysis"] += 4
        basis.append("tabular attachment")
    if extraction_fields:
        raw["information_extraction"] += 3 + len(extraction_fields)
        basis.append(f"explicit extraction targets ({len(extraction_fields)})")
    if ARITH_RE.search(text):
        raw["mathematical_computation"] += 3
        basis.append("arithmetic expression detected")
    # A research report grounded on an attached paper is document analysis with a report output.
    if raw["research_report"] and ("pdf" in attachment_kinds or "text" in attachment_kinds) and raw["document_analysis"] >= raw["research_report"] - 1:
        raw["document_analysis"] += 1
    total = sum(raw.values())
    if total == 0:
        return "general_generation", {"general_generation": 1.0}, "no cues matched; defaulted to general generation"
    scores = {k: round(v / total, 3) for k, v in sorted(raw.items(), key=lambda kv: -kv[1]) if v > 0}
    best = max(raw, key=raw.get)
    return best, scores, " + ".join(basis)


DOMAIN_CUES: dict[str, tuple[str, ...]] = {
    "audio_processing": ("audio", "speech", "speaker diarization", "diarization", "transcrib", "whisper", "asr", "podcast", "voice", "acoustic"),
    "image_understanding": ("image", "vision", "ocr", "object detection", "segmentation", "photo", "screenshot", "visual", "multimodal"),
    "machine_learning": ("machine learning", "deep learning", "neural", "model training", "fine-tune", "finetune", "classifier", "transformer", "llm", "rag", "embedding", "pytorch", "tensorflow", "inference pipeline"),
    "software_development": ("api", "microservice", "backend", "frontend", "react", "fastapi", "python", "typescript", "golang", "database", "sql", "redis", "docker", "kubernetes", "rate limiter", "architecture", "rest", "graphql", "system design", "software"),
    "business_planning": ("business plan", "go-to-market", "gtm", "pricing", "revenue", "startup", "saas", "market", "tam", "sam", "som", "financial", "monetiz", "roadmap", "kpi", "roi"),
}


def detect_domain(text: str, attachment_kinds: list[str], task_category: str) -> str:
    """Detect the high-level domain for universal solution framing."""
    if task_category == "mathematical_computation":
        return "mathematical"
    if task_category == "data_analysis" or "csv" in attachment_kinds:
        return "data_analysis"
    if "pdf" in attachment_kinds or "text" in attachment_kinds or task_category in ("document_analysis", "research_report", "summarization", "information_extraction"):
        return "research_paper"
    low = text.lower()
    best_domain, best_hits = "general_knowledge", 0
    for domain, cues in DOMAIN_CUES.items():
        hits = sum(1 for c in cues if c in low)
        if hits > best_hits:
            best_domain, best_hits = domain, hits
    return best_domain
