import pytest

from .conftest import DEMO, run

UNIVERSAL_CASES = [
    ("audio_processing", "Design a real-time speaker diarization pipeline with low latency", None, True),
    ("software_development", "Design a distributed rate limiter microservice in Python with Redis and FastAPI", None, True),
    ("machine_learning", "Design a machine learning pipeline to train and serve a multi-class text classifier", None, True),
    ("research_paper", DEMO, "synthetic_raga_paper.pdf", True),
    ("mathematical", "Calculate (18 * 4) + 120 / 5", None, False),
    ("business_planning", "Create a go-to-market and pricing strategy for a B2B SaaS analytics startup", None, True),
    ("image_understanding", "Design an image understanding pipeline for defect detection and OCR on factory photos", None, True),
    ("audio_processing", "Design an audio processing and transcription pipeline for multi-speaker podcasts", None, True),
    ("data_analysis", "Analyze this CSV dataset for trends, anomalies and correlations with charts", "synthetic_product_metrics.csv", True),
    ("general_knowledge", "Explain how DNS resolution works", None, False),
]


@pytest.mark.parametrize("expected_domain,text,sample,expect_arch", UNIVERSAL_CASES)
def test_universal_output_contract_across_all_categories(client, expected_domain, text, sample, expect_arch):
    data = {"request_text": text}
    if sample:
        data["sample"] = sample
    r = client.post("/api/requests", data=data)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    u = client.post(f"/api/requests/{rid}/understand")
    assert u.status_code == 200, u.text
    assert not u.json()["interpretation"]["blocking_issues"]

    g = client.post(f"/api/requests/{rid}/strategies/generate")
    assert g.status_code == 201, g.text
    sid = g.json()["recommended_id"] or g.json()["strategies"][0]["id"]

    # PHASE 1 CHECK (BEFORE EXECUTE): proposal, architecture, workflow, projected resources, and planning consumption must already exist
    s_before = client.get(f"/api/strategies/{sid}").json()
    prop = s_before["proposal"]
    assert prop is not None and prop["ready"] is True
    assert prop["domain"] == expected_domain
    assert prop["proposed_solution_markdown"]
    assert "flowchart" in prop["workflow_mermaid"]
    assert "flowchart" in prop["execution_graph_mermaid"]
    if expect_arch:
        assert prop["architecture_mermaid"] is not None
    else:
        assert prop["architecture_mermaid"] is None
    assert "projected_resources" in prop
    assert prop["planning_consumption"]["latency_ms"] >= 0

    ex = run(client, sid)
    assert ex["status"] in ("completed", "completed_with_warnings")

    res = client.get(f"/api/executions/{ex['id']}/result")
    assert res.status_code == 200, res.text
    body = res.json()["result"]
    md = body["markdown"]
    uc = body["json"]["universal_contract"]

    assert uc["domain"] == expected_domain
    assert uc["sections"] == ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M"]
    for heading in (
        "## A. Input Understanding",
        "## B. Problem Analysis and Requirements",
        "## C. Proposed Solution",
        "## D. Alternative Solutions and Comparison",
        "## E. Recommended Architecture",
        "## F. Dynamic Execution Workflow",
        "## G. Visual Execution Graph",
        "## H. Technology, Model and Tool Selection",
        "## I. Detailed Implementation Roadmap",
        "## J. Projected Resource and Cost Estimation",
        "## K. Actual NeuroRoute Execution Analytics",
        "## L. Verification, Confidence and Limitations",
        "## M. Final Recommendation",
    ):
        assert heading in md, f"Missing {heading} for {expected_domain}"

    # Proportional architecture diagram
    if expect_arch:
        assert uc["architecture_mermaid"] is not None
    else:
        assert uc["architecture_mermaid"] is None

    # Dynamic workflow & execution graph are always generated from the actual graph
    assert "flowchart" in uc["workflow_mermaid"]
    assert "flowchart" in uc["execution_graph_mermaid"]

    # Strict resource separation: deterministic runs never report local counts as LLM tokens
    actual = uc["actual_analytics"]
    assert actual["llm_calls"] == 0
    assert actual["llm_total_tokens"] == 0
    assert actual["total_duration_ms"] > 0
    assert uc["planning_consumption"] is not None


def test_plan_revision_resets_approval_and_requires_reapproval(client):
    r = client.post("/api/requests", data={"request_text": "Design a distributed cache service"}).json()
    client.post(f"/api/requests/{r['id']}/understand").raise_for_status()
    g = client.post(f"/api/requests/{r['id']}/strategies/generate").json()
    sid = g["strategies"][0]["id"]

    assert client.post(f"/api/strategies/{sid}/approve").status_code == 200
    rev = client.post(f"/api/strategies/{sid}/revise", json={"objective": "Updated objective"})
    assert rev.status_code == 200
    assert rev.json()["approved_at"] is None
    # Cannot execute until re-approved
    assert client.post("/api/executions", json={"strategy_id": sid}).status_code == 409
