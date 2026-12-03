from pathlib import Path

import pytest

from app.schemas.core import Preferences, StrategySpec
from app.services.capabilities.catalog import Component, _CACHE, capability_status, components
from app.services.intelligence import strategy_comparator, strategy_generator
from app.services.intelligence.request_understanding import understand
from app.services.intelligence.task_classifier import classify
from app.services.orchestration.graph import GraphValidationError, topological_order, validate_spec

from .conftest import DEMO, SAMPLES

PDF = {"id": 1, "name": "paper.pdf", "kind": "pdf", "path": str(SAMPLES / "synthetic_raga_paper.pdf"), "size_bytes": 100}
CSV = {"id": 2, "name": "m.csv", "kind": "csv", "path": str(SAMPLES / "synthetic_product_metrics.csv"), "size_bytes": 100}


@pytest.mark.parametrize("text,kinds,expected", [
    (DEMO, ["pdf"], "document_analysis"),
    ("Analyze this dataset and identify trends with charts", ["csv"], "data_analysis"),
    ("Calculate 12 * (4 + 5)", [], "mathematical_computation"),
    ("Compare REST versus GraphQL", [], "comparison"),
    ("Summarize the key points", ["text"], "summarization"),
])
def test_task_classification(text, kinds, expected):
    cat, scores, basis = classify(text, kinds)
    assert cat == expected
    assert abs(sum(scores.values()) - 1) < 0.01 and basis


def test_structured_interpretation_document():
    i = understand(DEMO, [PDF], Preferences())
    assert i.task_category == "document_analysis"
    assert set(i.aspects) >= {"contributions", "limitations"}
    assert "validation" in i.required_capabilities and "semantic_search" in i.required_capabilities
    assert i.input_token_count > 300 and not i.blocking_issues
    assert i.steps[0].id == "ingest" and all(d in {s.id for s in i.steps} for s in i.steps for d in s.depends_on)


def test_interpretation_blocks_missing_document_and_flags_web():
    i = understand("Summarize the attached paper using web sources", [], Preferences())
    assert i.blocking_issues
    assert any(u["capability"] == "web_research" for u in i.unavailable_capabilities)


def test_extraction_fields_detected():
    i = understand("Extract the dataset size, accuracy and number of vocalists from this paper.", [PDF], Preferences())
    assert i.task_category == "information_extraction"
    assert "field:accuracy" in i.aspects


def test_capability_matching_reports_fallback_only_without_llm():
    caps = {c["id"]: c for c in capability_status(components())}
    assert caps["semantic_search"]["availability"] == "available"
    assert caps["text_generation"]["availability"] == "fallback_only"
    assert caps["web_research"]["availability"] == "unavailable"


def test_strategies_are_dynamic_and_distinct():
    i = understand(DEMO, [PDF], Preferences())
    specs, notes = strategy_generator.generate(i)
    assert 2 <= len(specs) <= 3
    sigs = {strategy_generator.signature(s) for s in specs}
    assert len(sigs) == len(specs)
    ha = next(s for s in specs if s.strategy_type == "high_accuracy")
    # one parallel branch per analysis aspect
    assert sum(1 for n in ha.nodes if n.operator == "analyze_aspects" and n.key.startswith("analyze_")) == len([a for a in i.aspects if a != "summary"])
    assert any(e.dependency_type == "conditional" for e in ha.edges)
    # different aspects -> different graph
    i2 = understand("Identify the limitations and future work of this paper", [PDF], Preferences())
    ha2 = next(s for s in strategy_generator.generate(i2)[0] if s.strategy_type == "high_accuracy")
    assert {n.key for n in ha.nodes} != {n.key for n in ha2.nodes}
    for s in specs:
        validate_spec(s)


def test_single_viable_strategy_is_explained():
    i = understand("Calculate (3 + 4) * 2", [], Preferences())
    specs, notes = strategy_generator.generate(i)
    assert len(specs) == 1 and any("Only one viable" in n for n in notes)


def test_data_strategies():
    i = understand("Analyze this dataset, identify trends and anomalies and generate visualizations.", [CSV], Preferences())
    specs, _ = strategy_generator.generate(i)
    assert [s.strategy_type for s in specs] == ["balanced", "high_accuracy", "cost_efficient"]
    ha = specs[1]
    assert {"trends", "anomalies", "correlations"} <= {n.key for n in ha.nodes}


def test_schema_validation_rejects_bad_specs():
    with pytest.raises(ValueError):
        StrategySpec(name="x", strategy_type="t", description="d", objective="o",
                     nodes=[{"key": "a", "node_type": "input", "name": "A", "operator": "ingest_input", "component_id": "local/input-ingest", "description": ""}],
                     edges=[{"source": "a", "target": "missing"}])


def _spec(nodes, edges):
    return StrategySpec(name="t", strategy_type="t", description="", objective="",
                        nodes=[{"key": k, "node_type": t, "name": k, "operator": op, "component_id": c, "description": "", "inputs": i, "outputs": o}
                               for k, t, op, c, i, o in nodes], edges=[{"source": s, "target": t} for s, t in edges])


def test_cycle_detection():
    with pytest.raises(GraphValidationError):
        topological_order(["a", "b", "c"], [("a", "b"), ("b", "c"), ("c", "b")])


def test_dependency_resolution_order():
    assert topological_order(["d", "a", "b", "c"], [("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")]) == ["a", "b", "c", "d"]


def test_contract_validation():
    bad = _spec([("in", "input", "ingest_input", "local/input-ingest", [], ["request"]),
                 ("x", "document_extraction", "extract_text", "local/pypdf-extractor", ["documents"], ["doc_text"]),
                 ("out", "final_output", "final_output", "local/final-output", ["report"], ["result"])], [("in", "x"), ("x", "out")])
    with pytest.raises(GraphValidationError) as e:
        validate_spec(bad)
    assert any("documents" in p for p in e.value.problems)


def test_cost_calculation_uses_configured_pricing_only():
    i = understand(DEMO, [PDF], Preferences())
    llm = Component("anthropic/test-model", "anthropic", "test-model", "llm", ["reasoning"], ["analyze_aspects", "summarize", "generate_text", "cross_section_reasoning"],
                    "test", privacy="cloud", quality_tier=3, price_in_per_mtok=3.0, price_out_per_mtok=15.0, availability="configured")
    unpriced = Component("openai/unpriced", "openai", "unpriced", "llm", ["reasoning"], ["analyze_aspects"], "test", privacy="cloud", quality_tier=2,
                         price_in_per_mtok=None, price_out_per_mtok=None, availability="configured")
    saved = list(components())
    try:
        _CACHE["all"] = saved + [llm]
        spec = next(s for s in strategy_generator.generate(i)[0] if s.strategy_type == "high_accuracy")
        m = strategy_comparator.estimate(spec, i)
        llm_nodes = [n for n in spec.nodes if n.component_id == llm.id]
        assert llm_nodes
        expected = sum((m["nodes"][n.key]["input_tokens"] * 3.0 + m["nodes"][n.key]["output_tokens"] * 15.0) / 1e6 for n in llm_nodes)
        assert m["cost_usd"]["value"] == pytest.approx(expected, rel=1e-6)
        assert m["privacy"]["cloud_nodes"]
        _CACHE["all"] = saved + [unpriced]
        spec2 = next(s for s in strategy_generator.generate(i)[0] if s.strategy_type == "balanced")
        assert strategy_comparator.estimate(spec2, i)["cost_usd"]["value"] is None  # never guessed
    finally:
        _CACHE["all"] = saved


def test_token_estimates_scale_with_input():
    i = understand(DEMO, [PDF], Preferences())
    spec = strategy_generator.generate(i)[0][0]
    m1 = strategy_comparator.estimate(spec, i)
    i.input_token_count *= 4
    m2 = strategy_comparator.estimate(spec, i)
    assert m2["tokens"]["processed_local_count"] > m1["tokens"]["processed_local_count"]
    assert m1["cost_usd"]["value"] == 0.0


def test_recommendation_respects_privacy_constraint():
    metrics = {1: {"quality": {"score": 90}, "latency_ms": {"critical_path": 100}, "cost_usd": {"value": 0.0}, "processing_modes": {"llm_nodes": ["a"]},
                   "privacy": {"cloud_nodes": ["a"]}, "validation_depth": "Extensive", "stages": 10},
               2: {"quality": {"score": 60}, "latency_ms": {"critical_path": 50}, "cost_usd": {"value": 0.0}, "processing_modes": {"llm_nodes": []},
                   "privacy": {"cloud_nodes": []}, "validation_depth": "Standard", "stages": 6}}
    best, reason, violations = strategy_comparator.recommend(metrics, {1: "Cloud", 2: "Local"}, {"privacy": "local_only", "quality": "high"})
    assert best == 2 and violations[1]
