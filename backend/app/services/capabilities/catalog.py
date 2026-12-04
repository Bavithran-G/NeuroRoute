"""Capability and component registry.

A *capability* is an abstract computational ability (e.g. retrieval).
A *component* is a concrete implementation that provides capabilities:
a local deterministic module or a language model behind a provider adapter.

Availability is computed from the real environment at runtime: local
components are checked by importing their dependencies, LLM components are
listed only as `configured` when credentials/hosts are present. Nothing is
advertised as available without a check.
"""
from __future__ import annotations

import importlib
from dataclasses import asdict, dataclass, field

from app.core.config import settings

LOCAL = "neuroroute-local"


@dataclass
class Component:
    id: str
    provider: str
    model_name: str
    model_type: str  # deterministic | llm
    capabilities: list[str]
    operators: list[str]
    description: str
    privacy: str = "local"  # local | cloud
    quality_tier: int = 1  # 1 basic, 2 standard, 3 strong (relative, used for heuristic quality only)
    base_ms: float = 5.0  # default latency calibration (labelled 'default calibration' in estimates)
    ms_per_1k_tokens: float = 2.0
    price_in_per_mtok: float | None = 0.0  # USD; local components cost 0, LLM pricing must be configured
    price_out_per_mtok: float | None = 0.0
    requires: list[str] = field(default_factory=list)  # python modules
    availability: str = "unknown"
    availability_detail: str = ""
    context_limit: int | None = None
    pricing_tier: str = "local"
    last_checked_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CapabilityDef:
    id: str
    category: str
    description: str
    input_types: list[str]
    output_types: list[str]
    privacy: str = "local-capable"
    constraints: str = ""


CAPABILITIES: list[CapabilityDef] = [
    CapabilityDef("request_ingestion", "input", "Capture request text, attachments and constraints.", ["text", "file"], ["context"]),
    CapabilityDef("document_extraction", "document", "Extract plain text from PDF / text documents.", ["pdf", "text"], ["text"]),
    CapabilityDef("document_understanding", "document", "Detect document structure (sections, headings).", ["text"], ["sections"]),
    CapabilityDef("data_transformation", "processing", "Chunking, merging and reshaping intermediate data.", ["text", "json"], ["json"]),
    CapabilityDef("embedding_generation", "retrieval", "Vector representations of text chunks.", ["chunks"], ["vectors"]),
    CapabilityDef("semantic_search", "retrieval", "Similarity / keyword search over indexed chunks.", ["vectors", "query"], ["evidence"]),
    CapabilityDef("retrieval_augmented_generation", "retrieval", "Ground generation on retrieved evidence.", ["evidence"], ["text"]),
    CapabilityDef("classification", "analysis", "Classify sentences/requests into categories.", ["text"], ["labels"]),
    CapabilityDef("information_extraction", "analysis", "Extract claims, entities or fields from text.", ["text", "evidence"], ["findings"]),
    CapabilityDef("summarization", "analysis", "Condense text into key points.", ["text"], ["summary"]),
    CapabilityDef("reasoning", "analysis", "Multi-step analytical reasoning over evidence.", ["evidence"], ["findings"], constraints="Open-ended reasoning requires a language model."),
    CapabilityDef("text_generation", "generation", "Free-form natural language generation.", ["prompt"], ["text"], constraints="Requires a language model."),
    CapabilityDef("structured_output_generation", "generation", "Produce schema-conformant reports (Markdown/JSON).", ["findings"], ["report"]),
    CapabilityDef("validation", "quality", "Evidence, schema and agreement validation.", ["findings"], ["validation"]),
    CapabilityDef("data_analysis", "data", "Descriptive statistics, trends, correlations, anomalies.", ["csv"], ["statistics"]),
    CapabilityDef("visualization", "data", "Chart specifications rendered by the frontend.", ["statistics"], ["chart_spec"]),
    CapabilityDef("mathematical_computation", "compute", "Safe arithmetic evaluation (AST-whitelisted).", ["expression"], ["number"]),
    CapabilityDef("conditional_routing", "control", "Branch selection based on intermediate results.", ["json"], ["branch"]),
    CapabilityDef("web_research", "research", "Search the public web.", ["query"], ["documents"], constraints="No web-search integration is implemented."),
    CapabilityDef("image_understanding", "vision", "Interpret images.", ["image"], ["text"], constraints="No vision component is implemented."),
    CapabilityDef("code_execution", "compute", "Execute user code in a sandbox.", ["code"], ["output"], constraints="Disabled by security policy: no sandbox is configured."),
    CapabilityDef("translation", "generation", "Translate text between languages.", ["text"], ["text"], constraints="Requires a language model."),
]

LLM_OPERATORS = ["analyze_aspects", "summarize", "generate_text", "cross_section_reasoning"]
LLM_CAPS = ["text_generation", "reasoning", "summarization", "information_extraction", "structured_output_generation", "translation", "retrieval_augmented_generation"]


def _local_components() -> list[Component]:
    c = Component
    return [
        c("local/input-ingest", LOCAL, "input-ingest", "deterministic", ["request_ingestion"], ["ingest_input"], "Loads request text, attachment metadata and constraints.", base_ms=2, ms_per_1k_tokens=0.2),
        c("local/pypdf-extractor", LOCAL, "pypdf", "deterministic", ["document_extraction"], ["extract_text"], "PDF/text extraction using pypdf.", requires=["pypdf"], base_ms=20, ms_per_1k_tokens=6),
        c("local/pdfium-extractor", LOCAL, "pypdfium2", "deterministic", ["document_extraction"], ["extract_text"], "Alternative PDF extraction using PDFium (pypdfium2).", requires=["pypdfium2"], base_ms=25, ms_per_1k_tokens=5),
        c("local/raw-text-decoder", LOCAL, "raw-decode", "deterministic", ["document_extraction"], ["extract_text"], "Last-resort byte decoding for text-like files.", base_ms=2, ms_per_1k_tokens=0.5),
        c("local/heading-segmenter", LOCAL, "heading-segmenter", "deterministic", ["document_understanding"], ["segment_sections"], "Regex heading detection for scientific documents.", base_ms=2, ms_per_1k_tokens=0.6),
        c("local/sentence-chunker", LOCAL, "sentence-chunker", "deterministic", ["data_transformation"], ["chunk_text"], "Sentence-window chunking with overlap.", base_ms=2, ms_per_1k_tokens=0.8),
        c("local/tfidf-embedder", LOCAL, "tfidf-sparse", "deterministic", ["embedding_generation"], ["embed_chunks"], "Lexical TF-IDF vectors (sparse). Not a neural embedding model.", base_ms=5, ms_per_1k_tokens=2.5, quality_tier=1),
        c("local/tfidf-retriever", LOCAL, "tfidf-cosine", "deterministic", ["semantic_search"], ["retrieve_evidence"], "Cosine similarity over TF-IDF vectors.", base_ms=3, ms_per_1k_tokens=1.0, quality_tier=2),
        c("local/bm25-retriever", LOCAL, "bm25", "deterministic", ["semantic_search"], ["retrieve_evidence"], "Okapi BM25 keyword ranking.", base_ms=3, ms_per_1k_tokens=1.2, quality_tier=1),
        c("local/hybrid-retriever", LOCAL, "tfidf+bm25", "deterministic", ["semantic_search"], ["retrieve_evidence"], "Rank fusion of TF-IDF cosine and BM25.", base_ms=5, ms_per_1k_tokens=2.0, quality_tier=2),
        c("local/cue-classifier", LOCAL, "cue-lexicon", "deterministic", ["classification"], ["classify_sentences"], "Weighted cue-lexicon sentence role classifier.", base_ms=3, ms_per_1k_tokens=1.5),
        c("local/textrank-summarizer", LOCAL, "textrank", "deterministic", ["summarization"], ["summarize"], "Extractive TextRank summarisation.", base_ms=10, ms_per_1k_tokens=6, quality_tier=1),
        c("local/extractive-analyzer", LOCAL, "extractive-analyzer", "deterministic", ["information_extraction", "reasoning"], ["analyze_aspects"], "Extractive aspect analysis: cue scoring + retrieval rank. Selects source sentences; does not generate text.", base_ms=5, ms_per_1k_tokens=2.0, quality_tier=1),
        c("local/cross-section-reasoner", LOCAL, "consolidator", "deterministic", ["reasoning"], ["cross_section_reasoning"], "Deduplicates and cross-references findings across branches.", base_ms=3, ms_per_1k_tokens=1.0, quality_tier=1),
        c("local/merge", LOCAL, "merge", "deterministic", ["data_transformation"], ["merge"], "Merges outputs from parallel branches.", base_ms=1, ms_per_1k_tokens=0.2),
        c("local/condition-router", LOCAL, "condition-router", "deterministic", ["conditional_routing"], ["decide"], "Evaluates a declared condition on upstream output.", base_ms=1, ms_per_1k_tokens=0.1),
        c("local/evidence-validator", LOCAL, "evidence-validator", "deterministic", ["validation"], ["validate_evidence"], "Checks claim-to-evidence support and aspect coverage.", base_ms=3, ms_per_1k_tokens=1.5),
        c("local/schema-validator", LOCAL, "schema-validator", "deterministic", ["validation"], ["validate_structure"], "Validates findings against the output schema.", base_ms=1, ms_per_1k_tokens=0.3),
        c("local/agreement-validator", LOCAL, "agreement-validator", "deterministic", ["validation"], ["validate_agreement"], "Compares two independent analyses for agreement.", base_ms=2, ms_per_1k_tokens=0.8),
        c("local/report-builder", LOCAL, "report-builder", "deterministic", ["structured_output_generation"], ["generate_report"], "Assembles a Markdown + JSON report from findings.", base_ms=2, ms_per_1k_tokens=0.5),
        c("local/final-output", LOCAL, "final-output", "deterministic", ["structured_output_generation"], ["final_output"], "Publishes the final result.", base_ms=1, ms_per_1k_tokens=0.1),
        c("local/csv-loader", LOCAL, "pandas-csv", "deterministic", ["document_extraction", "data_analysis"], ["load_dataset"], "CSV ingestion with pandas.", requires=["pandas"], base_ms=15, ms_per_1k_tokens=2),
        c("local/stats-engine", LOCAL, "numpy-stats", "deterministic", ["data_analysis"], ["profile_data", "analyze_trends", "detect_anomalies", "analyze_correlations"], "Descriptive statistics, OLS trends, z-score anomalies, Pearson correlation.", requires=["numpy", "pandas"], base_ms=8, ms_per_1k_tokens=2, quality_tier=2),
        c("local/stats-verifier", LOCAL, "stats-recompute", "deterministic", ["validation", "data_analysis"], ["validate_statistics"], "Independently recomputes reported statistics to verify them.", requires=["numpy", "pandas"], base_ms=5, ms_per_1k_tokens=1),
        c("local/chart-spec-builder", LOCAL, "chart-spec", "deterministic", ["visualization"], ["build_charts"], "Builds chart specifications from computed statistics.", base_ms=2, ms_per_1k_tokens=0.5),
        c("local/safe-math", LOCAL, "ast-evaluator", "deterministic", ["mathematical_computation"], ["compute_math"], "Whitelisted AST arithmetic evaluator (no eval).", base_ms=1, ms_per_1k_tokens=0.1, quality_tier=3),
        c("local/math-verifier", LOCAL, "fraction-recompute", "deterministic", ["validation", "mathematical_computation"], ["verify_math"], "Recomputes with exact rational arithmetic where possible.", base_ms=1, ms_per_1k_tokens=0.1),
        c("local/outline-generator", LOCAL, "outline-template", "deterministic", ["text_generation"], ["generate_text"], "Deterministic fallback: builds a structured outline from request terms and attached text. Does not reason or write prose.", base_ms=2, ms_per_1k_tokens=0.5, quality_tier=0),
    ]


_CONTEXT_HINTS = {
    "gemini-2.5-flash": 1_048_576,
    "gemini-2.0-flash": 1_048_576,
    "gemini-1.5-flash": 1_048_576,
    "openai/gpt-oss-120b": 131_072,
    "openai/gpt-oss-20b": 131_072,
    "qwen/qwen3.8-27b": 131_072,
    "@cf/meta/llama-3.1-8b-instruct": 128_000,
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": 128_000,
}

_PROVIDER_HEALTH: dict[str, dict] = {}


def _llm_components() -> list[Component]:
    comps: list[Component] = []
    for model in settings.gemini_models if settings.gemini_api_key else []:
        pin, pout = settings.price_for(model)
        comps.append(Component(
            f"gemini/{model}", "gemini", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"Google Gemini API model {model}.", privacy="cloud", quality_tier=3,
            base_ms=900, ms_per_1k_tokens=220, price_in_per_mtok=pin, price_out_per_mtok=pout,
            context_limit=_CONTEXT_HINTS.get(model), pricing_tier="Free tier (quota-limited)" if pin is None else "Configured",
        ))
    for model in settings.groq_models if settings.groq_api_key else []:
        pin, pout = settings.price_for(model)
        tier = 3 if "120b" in model or "70b" in model else 2
        comps.append(Component(
            f"groq/{model}", "groq", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"Groq LPU inference model {model}.", privacy="cloud", quality_tier=tier,
            base_ms=350, ms_per_1k_tokens=90, price_in_per_mtok=pin, price_out_per_mtok=pout,
            context_limit=_CONTEXT_HINTS.get(model), pricing_tier="Free developer tier (rate-limited)" if pin is None else "Configured",
        ))
    for model in settings.cloudflare_models if (settings.cloudflare_account_id and settings.cloudflare_api_token) else []:
        pin, pout = settings.price_for(model)
        tier = 3 if "70b" in model else 2
        comps.append(Component(
            f"cloudflare/{model}", "cloudflare", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"Cloudflare Workers AI model {model}.", privacy="cloud", quality_tier=tier,
            base_ms=650, ms_per_1k_tokens=160, price_in_per_mtok=pin, price_out_per_mtok=pout,
            context_limit=_CONTEXT_HINTS.get(model), pricing_tier="Free tier (daily neuron quota)" if pin is None else "Configured",
        ))
    for model in settings.anthropic_models if settings.anthropic_api_key else []:
        pin, pout = settings.price_for(model)
        tier = 3 if "opus" in model or "sonnet" in model else 2
        comps.append(Component(
            f"anthropic/{model}", "anthropic", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"Anthropic Messages API model {model}.", privacy="cloud", quality_tier=tier,
            base_ms=1500, ms_per_1k_tokens=400, price_in_per_mtok=pin, price_out_per_mtok=pout,
            pricing_tier="Configured" if pin is not None else "Paid API (pricing not configured)",
        ))
    for model in settings.openai_models if settings.openai_api_key else []:
        pin, pout = settings.price_for(model)
        comps.append(Component(
            f"openai/{model}", "openai", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"OpenAI-compatible chat model {model}.", privacy="cloud", quality_tier=2,
            base_ms=1500, ms_per_1k_tokens=400, price_in_per_mtok=pin, price_out_per_mtok=pout,
            pricing_tier="Configured" if pin is not None else "Paid API (pricing not configured)",
        ))
    for model in settings.ollama_models if settings.ollama_host else []:
        comps.append(Component(
            f"ollama/{model}", "ollama", model, "llm", LLM_CAPS, LLM_OPERATORS,
            f"Local Ollama model {model}.", privacy="local", quality_tier=2,
            base_ms=3000, ms_per_1k_tokens=900, price_in_per_mtok=0.0, price_out_per_mtok=0.0,
            pricing_tier="Local ($0)",
        ))
    return comps


def _check_local(comp: Component) -> Component:
    missing = []
    for mod in comp.requires:
        try:
            importlib.import_module(mod)
        except Exception:
            missing.append(mod)
    comp.availability = "unavailable" if missing else "available"
    comp.availability_detail = f"missing python modules: {', '.join(missing)}" if missing else "dependency import check passed"
    return comp


def run_provider_check(provider: str) -> dict:
    from app.services.providers.llm_adapters import test_provider_connection

    res = test_provider_connection(provider)
    _PROVIDER_HEALTH[provider] = res
    _CACHE.pop("all", None)
    return res


def discover_components(check_network: bool = False) -> list[Component]:
    from app.services.providers.llm_adapters import test_provider_connection

    comps = [_check_local(c) for c in _local_components()]
    llm_comps = _llm_components()
    seen_providers = {c.provider for c in llm_comps}
    if check_network:
        for prov in seen_providers:
            _PROVIDER_HEALTH[prov] = test_provider_connection(prov)

    for c in llm_comps:
        cached = _PROVIDER_HEALTH.get(c.provider)
        if cached:
            c.availability = cached["status"]
            c.availability_detail = cached["detail"]
            c.last_checked_at = cached.get("checked_at")
        else:
            c.availability = "configured"
            c.availability_detail = "API key/host configured; run connection test to verify live reachability."
        comps.append(c)
    return comps


def provider_status() -> list[dict]:
    """Per-provider integration status, including providers that are not configured."""
    rows = [{
        "provider": LOCAL,
        "status": "available",
        "detail": "Built-in deterministic components (always on).",
        "models": len(_local_components()),
        "last_checked_at": None,
        "latency_ms": None,
        "pricing_tier": "Local ($0)",
    }]
    specs = [
        ("gemini", bool(settings.gemini_api_key and settings.gemini_models), settings.gemini_models, "NEURO_GEMINI_API_KEY", "Free tier (quota-limited)"),
        ("groq", bool(settings.groq_api_key and settings.groq_models), settings.groq_models, "NEURO_GROQ_API_KEY", "Free developer tier"),
        ("cloudflare", bool(settings.cloudflare_account_id and settings.cloudflare_api_token and settings.cloudflare_models), settings.cloudflare_models, "NEURO_CLOUDFLARE_ACCOUNT_ID and NEURO_CLOUDFLARE_API_TOKEN", "Free tier (daily neuron quota)"),
        ("anthropic", bool(settings.anthropic_api_key and settings.anthropic_models), settings.anthropic_models, "NEURO_ANTHROPIC_API_KEY", "Paid API"),
        ("openai", bool(settings.openai_api_key and settings.openai_models), settings.openai_models, "NEURO_OPENAI_API_KEY", "Paid / custom API"),
        ("ollama", bool(settings.ollama_host and settings.ollama_models), settings.ollama_models, "NEURO_OLLAMA_HOST", "Local ($0)"),
    ]
    for prov, enabled, models, env_hint, tier in specs:
        cached = _PROVIDER_HEALTH.get(prov)
        if not enabled:
            status = "not_configured"
            detail = f"Set {env_hint} to enable."
        elif cached:
            status = cached["status"]
            detail = cached["detail"]
        else:
            status = "configured"
            detail = f"Configured ({', '.join(models[:3])}); not yet tested."
        rows.append({
            "provider": prov,
            "status": status,
            "detail": detail,
            "models": len(models) if enabled else 0,
            "last_checked_at": cached.get("checked_at") if cached else None,
            "latency_ms": cached.get("latency_ms") if cached else None,
            "pricing_tier": tier,
        })
    return rows


def capability_status(components: list[Component]) -> list[dict]:
    out = []
    for cap in CAPABILITIES:
        providers = [c for c in components if cap.id in c.capabilities]
        usable = [c for c in providers if c.availability in ("available", "configured")]
        llm_usable = [c for c in usable if c.model_type == "llm"]
        if not usable:
            status = "unavailable"
        elif cap.id in ("text_generation", "reasoning", "translation", "retrieval_augmented_generation") and not llm_usable:
            status = "fallback_only"
        else:
            status = "available"
        out.append({
            **asdict(cap),
            "availability": status,
            "components": [c.id for c in providers],
            "usable_components": [c.id for c in usable],
            "note": (
                "Only deterministic fallback components are available (no language model configured)." if status == "fallback_only"
                else cap.constraints or ""
            ),
        })
    return out


_CACHE: dict[str, list[Component]] = {}


def components(refresh: bool = False) -> list[Component]:
    if refresh or "all" not in _CACHE:
        _CACHE["all"] = discover_components()
    return _CACHE["all"]


def component(component_id: str) -> Component | None:
    return next((c for c in components() if c.id == component_id), None)


def usable(c: Component | None) -> bool:
    return bool(c and c.availability in ("available", "configured"))
