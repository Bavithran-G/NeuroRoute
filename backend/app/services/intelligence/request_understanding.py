"""Request Understanding Engine.

Turns a natural-language request plus attachments into a schema-validated
TaskInterpretation. Deterministic rules always run; when a language model is
configured and privacy allows, it refines the objective/aspects, and the rules
remain a guardrail (unknown aspects and capabilities are dropped).
"""
from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

from app.schemas.core import Preferences, ProcessingStep, TaskInterpretation
from app.services.capabilities.catalog import capability_status, components
from app.services.intelligence.task_classifier import classify
from app.services.processing.documents import quick_token_count

ASPECT_SYNONYMS: dict[str, list[str]] = {
    "contributions": ["contribution", "novelty", "main idea", "key idea", "what it proposes", "innovation"],
    "limitations": ["limitation", "weakness", "shortcoming", "drawback", "critique", "gap", "flaw"],
    "methods": ["method", "methodology", "approach", "how it works", "technique"],
    "results": ["result", "performance", "evaluation", "findings", "outcome"],
    "future_work": ["future work", "open question", "next step"],
    "summary": ["summary", "summarize", "summarise", "overview", "tl;dr", "abstract"],
    "trends": ["trend", "over time", "growth", "decline"],
    "visualizations": ["visualiz", "visualis", "chart", "plot", "graph"],
    "correlations": ["correlat", "relationship between"],
    "anomalies": ["anomal", "outlier", "unusual"],
    "statistics": ["statistic", "distribution", "mean", "average", "describe the data"],
}
DOC_ASPECTS = ["summary", "contributions", "limitations", "methods", "results", "future_work"]
DATA_ASPECTS = ["statistics", "trends", "visualizations", "correlations", "anomalies"]


class _LLMRefinement(BaseModel):
    primary_objective: str
    aspects: list[str]
    expected_output: str


def _detect_aspects(low: str, category: str) -> list[str]:
    found = [a for a, syns in ASPECT_SYNONYMS.items() if any(s in low for s in syns)]
    if category in ("document_analysis", "research_report", "summarization"):
        found = [a for a in found if a in DOC_ASPECTS]
        if not found:
            found = ["summary", "contributions"]
        if category == "summarization" and "summary" not in found:
            found.insert(0, "summary")
    elif category == "data_analysis":
        found = [a for a in found if a in DATA_ASPECTS]
        found = list(dict.fromkeys(["statistics", *found]))
        if len(found) == 1:
            found += ["trends"]
    else:
        found = []
    return found


def _extraction_fields(text: str) -> list[str]:
    m = re.search(r"extract (?:the |all )?(.+?)(?: from | and validate|\.|$)", text, re.IGNORECASE)
    if not m:
        return []
    parts = re.split(r",|\band\b", m.group(1))
    return [p.strip().lower() for p in parts if 1 < len(p.strip()) < 40][:8]


def _constraints(low: str, prefs: Preferences) -> tuple[dict, list[str]]:
    warnings = []
    c = prefs.model_dump()
    cues = []
    if any(w in low for w in ("quick", "fast", "cheap", "brief")):
        cues.append("speed/cost cue in text")
        if prefs.quality == "balanced":
            c["quality"] = "fast"
    if any(w in low for w in ("thorough", "rigorous", "detailed", "comprehensive", "in-depth", "validate")):
        cues.append("thoroughness cue in text")
        if prefs.quality == "balanced":
            c["quality"] = "high"
    if any(w in low for w in ("confidential", "private", "sensitive", "pii")):
        cues.append("privacy cue in text")
        if prefs.privacy == "standard":
            c["privacy"] = "sensitive"
    if any(w in low for w in ("offline", "local only", "on-prem", "on premise")):
        c["privacy"] = "local_only"
        cues.append("local-only cue in text")
    m = re.search(r"\$\s?(\d+(?:\.\d+)?)", low)
    if m and prefs.max_budget_usd is None:
        c["max_budget_usd"] = float(m.group(1))
        cues.append("budget stated in text")
    if c["quality"] != prefs.quality:
        warnings.append(f"Quality preference inferred as '{c['quality']}' from request wording.")
    c["cues"] = cues
    return c, warnings


def _steps(category: str, aspects: list[str], has_doc: bool, has_csv: bool, needs_validation: bool, fmt: str) -> list[ProcessingStep]:
    S = ProcessingStep
    steps = [S(id="ingest", name="Request & input ingestion", capability="request_ingestion", rationale="Every strategy starts from the captured request and attachments.")]
    if category in ("document_analysis", "research_report", "summarization", "information_extraction", "comparison") and has_doc:
        steps += [
            S(id="extract", name="Document text extraction", capability="document_extraction", depends_on=["ingest"], rationale="The attached document must be converted to text."),
            S(id="structure", name="Structure detection & chunking", capability="document_understanding", depends_on=["extract"], rationale="Sections and chunks let analysis target the relevant parts."),
            S(id="index", name="Evidence indexing & retrieval", capability="semantic_search", depends_on=["structure"], rationale="Findings must be grounded in retrievable passages."),
        ]
        prev = "index"
        if category == "information_extraction":
            steps.append(S(id="extract_fields", name="Field extraction", capability="information_extraction", depends_on=[prev], rationale="Requested fields are pulled from the evidence."))
            prev = "extract_fields"
        else:
            for a in aspects:
                cap = "summarization" if a == "summary" else "information_extraction"
                steps.append(S(id=f"analyze_{a}", name=f"Analyse: {a.replace('_', ' ')}", capability=cap, depends_on=["index"], rationale=f"The request asks for {a.replace('_', ' ')}."))
            prev = "analysis"
            steps.append(S(id="analysis", name="Consolidate analysis", capability="reasoning", depends_on=[f"analyze_{a}" for a in aspects], rationale="Aspect results are combined into one set of findings."))
        if needs_validation:
            steps.append(S(id="validate", name="Evidence validation", capability="validation", depends_on=[prev], rationale="The request asks for validated / evidence-backed findings."))
            prev = "validate"
        steps.append(S(id="report", name=f"Structured report ({fmt})", capability="structured_output_generation", depends_on=[prev], rationale="The user expects a structured deliverable."))
    elif category == "data_analysis" and has_csv:
        steps += [S(id="load", name="Dataset loading", capability="data_analysis", depends_on=["ingest"], rationale="The CSV must be parsed."),
                  S(id="profile", name="Statistical profiling", capability="data_analysis", depends_on=["load"], rationale="Column types and descriptive statistics.")]
        for a in aspects:
            if a in ("trends", "correlations", "anomalies"):
                steps.append(S(id=a, name=f"Analyse {a}", capability="data_analysis", depends_on=["profile"], rationale=f"The request asks for {a}."))
        if "visualizations" in aspects:
            steps.append(S(id="charts", name="Visualisation specs", capability="visualization", depends_on=["profile"], rationale="The request asks for visualisations."))
        steps.append(S(id="validate", name="Statistics verification", capability="validation", depends_on=["profile"], rationale="Computed statistics are independently re-checked."))
        steps.append(S(id="report", name="Analysis report", capability="structured_output_generation", depends_on=["validate"], rationale="Results are assembled into a report."))
    elif category == "mathematical_computation":
        steps += [S(id="compute", name="Safe computation", capability="mathematical_computation", depends_on=["ingest"], rationale="An arithmetic expression was detected."),
                  S(id="verify", name="Exact re-computation", capability="validation", depends_on=["compute"], rationale="Results are verified with exact arithmetic."),
                  S(id="report", name="Result", capability="structured_output_generation", depends_on=["verify"], rationale="Return the verified value.")]
    else:
        steps += [S(id="generate", name="Content generation", capability="text_generation", depends_on=["ingest"], rationale="Open-ended request requiring generation."),
                  S(id="validate", name="Structure validation", capability="validation", depends_on=["generate"], rationale="Output is checked against the expected structure."),
                  S(id="report", name="Deliverable", capability="structured_output_generation", depends_on=["validate"], rationale="Return the deliverable.")]
    return steps


def understand(request_text: str, attachments: list[dict], prefs: Preferences, output_requirements: str | None = None) -> TaskInterpretation:
    """attachments: [{id, name, kind, path, size_bytes}]"""
    text = request_text.strip()
    low = f" {text.lower()} {(output_requirements or '').lower()} "
    kinds = [a["kind"] for a in attachments]
    has_doc = any(k in ("pdf", "text") for k in kinds)
    has_csv = "csv" in kinds
    candidate_fields = _extraction_fields(text) if (has_doc or "extract" in low or "parse" in low) else []
    aspect_like = any(any(syn in f for syns in ASPECT_SYNONYMS.values() for syn in syns) for f in candidate_fields)
    category, scores, basis = classify(text, kinds, None if aspect_like else candidate_fields)
    aspects = _detect_aspects(low, category)
    fields = _extraction_fields(text) if category == "information_extraction" else []
    if fields:
        aspects = [f"field:{f}" for f in fields]

    constraints, warnings = _constraints(low, prefs)
    fmt = prefs.output_format
    if "json" in low:
        fmt = "json"
    elif " table" in low and category != "data_analysis":
        fmt = "table"
    needs_validation = any(w in low for w in ("validat", "verif", "evidence", "check", "accurate", "fact")) or constraints["quality"] == "high"

    token_count = 0
    inputs_detected = []
    for a in attachments:
        n = quick_token_count(Path(a["path"]), a["kind"]) if a["kind"] != "csv" else 0
        token_count += n
        inputs_detected.append({"name": a["name"], "kind": a["kind"], "size_bytes": a["size_bytes"], "local_token_count": n, "is_sample": a.get("is_sample", False)})
    if not attachments:
        token_count = len(text.split())

    blocking, input_reqs = [], []
    if category in ("document_analysis", "summarization", "information_extraction") and not has_doc:
        input_reqs.append("A PDF or text document")
        blocking.append("This request refers to a document but none is attached. Attach a PDF/TXT/MD file and resubmit.")
    if category == "research_report" and not has_doc:
        input_reqs.append("Source documents")
        blocking.append("Web research is not integrated, so a research report needs at least one attached source document.")
    if category == "data_analysis" and not has_csv:
        input_reqs.append("A CSV dataset")
        blocking.append("Data analysis needs an attached CSV file.")
    if category == "mathematical_computation" and not re.search(r"\d", text):
        blocking.append("No numeric expression was found to compute.")
    if has_doc:
        input_reqs.append("Attached document(s)")
    if has_csv:
        input_reqs.append("Attached CSV dataset")

    caps = capability_status(components())
    cap_state = {c["id"]: c for c in caps}
    unavailable = []
    if any(w in low for w in ("web", "internet", "online", "google", "multiple sources")):
        unavailable.append({"capability": "web_research", "reason": cap_state["web_research"]["constraints"], "impact": "Only attached documents can be used as sources."})
        warnings.append("Web research was requested but is not integrated; strategies use attached documents only.")
    if any(w in low for w in ("image", "figure", "photo", "diagram")):
        unavailable.append({"capability": "image_understanding", "reason": cap_state["image_understanding"]["constraints"], "impact": "Figures are not interpreted; only extracted text is analysed."})
    if any(w in low for w in ("run this code", "execute code", "execute the code")):
        unavailable.append({"capability": "code_execution", "reason": cap_state["code_execution"]["constraints"], "impact": "Code will not be executed."})

    steps = _steps(category, aspects, has_doc, has_csv, needs_validation, fmt)
    required = list(dict.fromkeys(s.capability for s in steps))
    for cap in required:
        if cap_state.get(cap, {}).get("availability") == "fallback_only":
            warnings.append(f"'{cap}' has no language model available; a deterministic fallback component will be used and labelled as such.")

    n_points = len(steps) + (2 if token_count > 4000 else 1 if token_count > 1500 else 0) + (1 if needs_validation else 0)
    complexity = "high" if n_points >= 10 else "medium" if n_points >= 6 else "low"

    objective = {
        "document_analysis": f"Analyse the attached document for: {', '.join(a.replace('_', ' ') for a in aspects)}",
        "research_report": f"Produce a structured report from the attached sources covering: {', '.join(a.replace('_', ' ') for a in aspects)}",
        "summarization": "Summarise the attached document",
        "information_extraction": f"Extract {', '.join(fields) if fields else 'the requested information'} from the attached document",
        "data_analysis": f"Analyse the dataset: {', '.join(aspects)}",
        "mathematical_computation": "Compute the requested expression exactly",
        "comparison": "Compare the approaches described in the request",
        "general_generation": "Generate the requested content",
    }[category]
    if needs_validation and category not in ("mathematical_computation",):
        objective += ", with evidence validation"
    expected = {"markdown": "Structured Markdown report", "json": "JSON document", "table": "Tabular summary"}[fmt]

    interp = TaskInterpretation(
        primary_objective=objective, task_category=category, category_scores=scores, classifier_basis=f"rule-match scores from {basis}",
        aspects=aspects, required_capabilities=required, unavailable_capabilities=unavailable, input_requirements=input_reqs or ["Request text only"],
        inputs_detected=inputs_detected, expected_output=expected, output_format=fmt, steps=steps,
        validation_requirements=(["claim-evidence support", "required aspect coverage"] if needs_validation and category != "data_analysis" else
                                 ["independent recomputation of statistics"] if category == "data_analysis" else
                                 ["exact re-computation"] if category == "mathematical_computation" else ["output structure check"]),
        complexity=complexity, complexity_basis=f"{len(steps)} steps, {token_count} input tokens (local count), validation={'yes' if needs_validation else 'no'}",
        constraints=constraints, blocking_issues=blocking, warnings=warnings,
        interpretation_method="deterministic rules (task classifier + cue lexicons + capability registry)", input_token_count=token_count,
    )
    return _maybe_refine_with_llm(interp, text, prefs)


def _maybe_refine_with_llm(interp: TaskInterpretation, text: str, prefs: Preferences) -> TaskInterpretation:
    from app.services.providers.llm_service import structured_call, usable_llms

    llms = usable_llms(prefs.privacy)
    if not llms:
        return interp
    comp = llms[-1]  # cheapest tier is sufficient for interpretation
    allowed = set(DOC_ASPECTS + DATA_ASPECTS) | {a for a in interp.aspects}
    try:
        ref, _ = structured_call(
            comp,
            "You interpret computational requests. Fields: primary_objective (one sentence), aspects (subset of: "
            + ", ".join(sorted(allowed)) + "), expected_output (short phrase).",
            f"Request: {text}\nCategory (fixed): {interp.task_category}",
            _LLMRefinement, timeout=30,
        )
    except Exception as e:  # provider failure -> keep deterministic interpretation, but say so
        interp.warnings.append(f"LLM refinement skipped ({comp.id}): {str(e)[:120]}")
        return interp
    aspects = [a for a in ref.aspects if a in allowed] or interp.aspects
    data = interp.model_dump()
    data.update(primary_objective=ref.primary_objective, aspects=aspects, expected_output=ref.expected_output,
                interpretation_method=f"deterministic rules + LLM refinement ({comp.id}); aspects filtered to registry vocabulary")
    return TaskInterpretation.model_validate(data)
