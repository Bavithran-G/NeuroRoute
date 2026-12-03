from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.entities import ExecutionEvent, NodePayload, Telemetry

from .conftest import plan, run, wait_for


def _by_type(g, t):
    return next(s for s in g["strategies"] if s["strategy_type"] == t)


def test_request_creation_and_validation_errors(client):
    assert client.post("/api/requests", data={"request_text": "hi"}).status_code == 422
    r = client.post("/api/requests", data={"request_text": "Analyze this", "preferences": "{bad"})
    assert r.status_code == 422 and "error" in r.json()
    r = client.post("/api/requests", data={"request_text": "Analyze this file"}, files={"files": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 415
    r = client.post("/api/requests", data={"request_text": "Analyze this file"}, files={"files": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 415
    assert client.get("/api/requests/99999").status_code == 404


def test_upload_and_blocked_planning(client):
    r = client.post("/api/requests", data={"request_text": "Summarize the attached paper."}).json()
    u = client.post(f"/api/requests/{r['id']}/understand").json()
    assert u["status"] == "blocked"
    g = client.post(f"/api/requests/{r['id']}/strategies/generate")
    assert g.status_code == 422 and g.json()["error"]["blocking_issues"]
    txt = b"Abstract\nWe propose a method. We introduce a new loss.\nLimitations\nHowever, the method is limited to one dataset. It does not generalize.\n"
    r = client.post("/api/requests", data={"request_text": "Identify contributions and limitations of this paper"}, files={"files": ("p.txt", txt, "text/plain")})
    assert r.status_code == 201 and r.json()["attachments"][0]["kind"] == "text"


def test_approval_required_and_strategy_retrieval(client):
    req, g = plan(client)
    sid = g["recommended_id"]
    assert sid and g["recommendation"]
    assert client.post("/api/executions", json={"strategy_id": sid}).status_code == 409
    s = client.get(f"/api/strategies/{sid}").json()
    graph = client.get(f"/api/strategies/{sid}/graph").json()
    assert graph["nodes"] == s["graph"]["nodes"] and graph["edges"]
    cmp = client.post("/api/strategies/compare", json={"strategy_ids": [x["id"] for x in g["strategies"]]}).json()
    assert cmp["table"] and cmp["recommended_id"] == sid and cmp["node_differences"]
    listed = client.get(f"/api/requests/{req['id']}/strategies").json()
    assert {x["id"] for x in listed["strategies"]} == {x["id"] for x in g["strategies"]}
    a = client.post(f"/api/strategies/{sid}/approve").json()
    assert a["approved_at"] and "graph is acyclic" in a["checks"]
    assert client.post("/api/executions", json={"strategy_id": sid, "test_faults": {"rm_rf": True}}).status_code == 422


def test_sequential_execution_persistence_and_result(client):
    _, g = plan(client)
    ex = run(client, _by_type(g, "balanced")["id"])
    assert ex["status"] == "completed" and ex["confidence_state"] == "Verified"
    assert all(n["status"] == "completed" for n in ex["nodes"])
    # every node ran only after its dependencies completed
    by = {n["key"]: n for n in ex["nodes"]}
    for e in ex["edges"]:
        assert by[e["source"]]["completed_at"] <= by[e["target"]]["started_at"]
    res = client.get(f"/api/executions/{ex['id']}/result").json()
    assert "Main Contributions" in res["result"]["markdown"] and res["explain"]["why_strategy"]
    assert "No language model was used" in " ".join(res["explain"]["limitations"])
    trace = client.get(f"/api/executions/{ex['id']}/trace").json()
    assert all(n["telemetry"] for n in trace["nodes"])
    md = client.get(f"/api/executions/{ex['id']}/result/download?fmt=md")
    assert md.status_code == 200 and md.headers["content-disposition"].endswith('.md"')
    with SessionLocal() as db:
        tel = db.scalars(select(Telemetry).where(Telemetry.execution_id == ex["id"])).all()
        assert len(tel) == len(ex["nodes"]) and all(t.duration > 0 for t in tel)
        assert all(t.token_source == "local_count" and t.actual_cost == 0.0 for t in tel)
        evs = [e.event_type for e in db.scalars(select(ExecutionEvent).where(ExecutionEvent.execution_id == ex["id"]))]
        assert evs[0] == "execution_created" and evs[-1] == "execution_completed"
        assert db.scalars(select(NodePayload).where(NodePayload.execution_id == ex["id"])).first() is not None
    assert client.get(f"/api/executions/{ex['id']}/events").json()


def test_parallel_execution_and_conditional_branch(client):
    _, g = plan(client)
    ex = run(client, _by_type(g, "high_accuracy")["id"])
    assert ex["status"] == "completed"
    evs = client.get(f"/api/executions/{ex['id']}/events").json()
    started = [e for e in evs if e["type"] == "node_started" and e["node"].startswith("retrieve_")]
    first_done = min(i for i, e in enumerate(evs) if e["type"] == "node_completed" and e["node"].startswith("retrieve_"))
    assert sum(1 for e in started if evs.index(e) < first_done) >= 2, "per-aspect retrievals should run concurrently"
    statuses = {n["key"]: n["status"] for n in ex["nodes"]}
    assert statuses["chunk_flat"] == "skipped" and statuses["chunk_sections"] == "completed"
    assert any(e["type"] == "branch_selected" for e in evs)


def test_node_failure_fallback_replacement(client):
    _, g = plan(client)
    ex = run(client, _by_type(g, "balanced")["id"], {"fail_primary_extraction": True})
    by = {n["key"]: n for n in ex["nodes"]}
    assert by["extract"]["status"] == "failed" and by["extract"]["attempts"] == 2  # 1 retry then replacement
    alt = by["extract__alt1"]
    assert alt["status"] == "completed" and alt["component"]["id"] == "local/pdfium-extractor" and alt["added_by_replan"]
    assert ex["status"] == "completed" and ex["replans"][0]["action"] == "node_replacement"
    edges = {(e["source"], e["target"]): e for e in ex["edges"]}
    assert edges[("extract", "chunk")]["removed_by_replan"] and ("extract__alt1", "chunk") in edges


def test_retry_logic(client):
    _, g = plan(client)
    ex = run(client, _by_type(g, "balanced")["id"], {"fail_node_once": "analyze"})
    by = {n["key"]: n for n in ex["nodes"]}
    assert by["analyze"]["attempts"] == 2 and by["analyze"]["status"] == "completed"
    evs = client.get(f"/api/executions/{ex['id']}/events").json()
    assert any(e["type"] == "node_retrying" and e["node"] == "analyze" for e in evs)


def test_validation_replanning_recovers(client):
    _, g = plan(client)
    for t in ("balanced", "cost_efficient"):
        ex = run(client, _by_type(g, t)["id"], {"degrade_retrieval": True})
        assert ex["replans"] and ex["replans"][0]["action"] == "additional_retrieval"
        vals = {v["node"]: v["result"] for v in ex["validations"]}
        assert "failed" in vals.values()
        assert ex["status"] == "completed"  # recovered: the effective validation passed
        assert any(n["added_by_replan"] and n["status"] == "completed" for n in ex["nodes"])


def test_unrecoverable_validation_is_reported(client):
    _, g = plan(client, text="Identify the limitations and future work of the attached paper, with evidence.")
    ex = run(client, _by_type(g, "high_accuracy")["id"])
    assert ex["status"] == "completed_with_warnings" and ex["confidence_state"] in ("Partially verified", "Needs review")
    evs = client.get(f"/api/executions/{ex['id']}/events").json()
    review = [e for e in evs if e["type"] == "validation_accepted_for_review"]
    assert review and "Recovery stopped" in review[0]["data"]["reason"]
    assert len(ex["replans"]) == 1  # stopped once recovery did not improve the score


def test_cancellation(client):
    _, g = plan(client)
    s = _by_type(g, "high_accuracy")
    client.post(f"/api/strategies/{s['id']}/approve")
    ex = client.post("/api/executions", json={"strategy_id": s["id"]}).json()
    r = client.post(f"/api/executions/{ex['id']}/cancel")
    assert r.status_code == 200
    ex = wait_for(client, ex["id"])
    assert ex["status"] == "cancelled"
    assert any(n["status"] == "skipped" for n in ex["nodes"])
    assert client.post(f"/api/executions/{ex['id']}/cancel").status_code == 409


def test_data_and_math_flows(client):
    _, g = plan(client, text="Analyze this dataset, identify trends and anomalies and generate visualizations.", sample="synthetic_product_metrics.csv")
    ex = run(client, _by_type(g, "high_accuracy")["id"])
    res = client.get(f"/api/executions/{ex['id']}/result").json()["result"]
    assert ex["status"] == "completed" and res["charts"] and "errors" in res["json"]["anomalies"]
    assert any(a["value"] == 140 for a in res["json"]["anomalies"]["errors"])
    _, g = plan(client, text="Calculate (1250 * 1.18) / 3 + 2**10 - 7.5", sample=None)
    ex = run(client, g["strategies"][0]["id"])
    res = client.get(f"/api/executions/{ex['id']}/result").json()["result"]
    assert abs(res["json"]["math"]["value"] - ((1250 * 1.18) / 3 + 2 ** 10 - 7.5)) < 1e-9


def test_analytics_reflect_records(client):
    ov = client.get("/api/analytics/overview").json()
    listed = client.get("/api/executions").json()
    assert ov["total_executions"] == len(listed) > 0
    assert ov["replanning_events"] >= 1 and ov["model_usage"]
    f = client.get("/api/analytics/overview?status=cancelled").json()
    assert f["total_executions"] == sum(1 for e in listed if e["status"] == "cancelled")
    assert client.get("/api/analytics/strategies?strategy=high_accuracy").json()["strategies"][0]["strategy_type"] == "high_accuracy"
    assert client.get("/api/analytics/models").json()
    assert client.get("/api/analytics/telemetry?date_from=not-a-date").status_code == 422


def test_registry_endpoints(client):
    caps = client.get("/api/capabilities").json()
    assert any(c["name"] == "web_research" and c["availability"] == "unavailable" for c in caps)
    provs = client.get("/api/providers").json()
    assert all(p["model_type"] == "deterministic" for p in provs)
    h = client.get("/api/providers/health").json()
    assert h["mode"] == "deterministic-demo"
    assert not any("key" in str(v).lower() and "sk-" in str(v) for v in h["providers"])


def test_pause_and_resume_at_node_boundaries(client):
    import asyncio

    from app.models.entities import Execution, Strategy
    from app.services.orchestration.engine import ExecutionEngine, prepare_execution

    _, g = plan(client)
    sid = _by_type(g, "cost_efficient")["id"]
    client.post(f"/api/strategies/{sid}/approve")
    with SessionLocal() as db:
        ex = prepare_execution(db, db.get(Strategy, sid), {})
        ex.control = "pause"  # paused before the first node can start
        db.commit()
        eid = ex.id

    async def scenario():
        task = asyncio.create_task(ExecutionEngine(eid).run())
        await asyncio.sleep(0.8)
        with SessionLocal() as db:
            row = db.get(Execution, eid)
            assert row.status == "paused"
            assert all(n.status == "pending" for n in row.nodes)  # nothing ran while paused
            row.control = "run"
            db.commit()
        await asyncio.wait_for(task, timeout=30)

    asyncio.run(scenario())
    ex = client.get(f"/api/executions/{eid}").json()
    assert ex["status"] == "completed"
    types = [e["type"] for e in client.get(f"/api/executions/{eid}/events").json()]
    assert types.index("execution_paused") < types.index("execution_resumed") < types.index("node_started")
