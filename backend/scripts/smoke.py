"""End-to-end smoke run through the HTTP API (in-process). Usage: python scripts/smoke.py [db-path]"""
import json
import os
import sys
import tempfile
import time

db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.mkdtemp(), "smoke.db")
os.environ["NEURO_DATABASE_URL"] = f"sqlite:///{db}"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

DEMO = ("Analyze an uploaded research paper, extract its main contributions, identify limitations, retrieve supporting evidence from the document, "
        "validate the findings and generate a structured research report.")


def wait(c, eid, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        ex = c.get(f"/api/executions/{eid}").json()
        if ex["status"] in ("completed", "completed_with_warnings", "failed", "cancelled"):
            return ex
        time.sleep(0.2)
    raise TimeoutError


with TestClient(app) as c:
    auth_res = c.post("/api/auth/register", json={"name": "Smoke Tester", "email": "smoke@neuroroute.local", "password": "smokepassword"})
    if auth_res.status_code == 201:
        c.headers.update({"Authorization": f"Bearer {auth_res.json()['token']}"})
    r = c.post("/api/requests", data={"request_text": DEMO, "sample": "synthetic_raga_paper.pdf", "preferences": json.dumps({"quality": "balanced"})}).json()
    u = c.post(f"/api/requests/{r['id']}/understand").json()["interpretation"]
    print("category:", u["task_category"], "aspects:", u["aspects"], "complexity:", u["complexity"])
    g = c.post(f"/api/requests/{r['id']}/strategies/generate").json()
    print("notes:", g["notes"])
    print("recommendation:", g["recommendation"][:200])
    for s in g["strategies"]:
        m = s["metrics"]
        print(f"  [{s['id']}] {s['name']}: {m['stages']} nodes, q={m['quality']['score']}, lat={m['latency_ms']['critical_path']}ms, val={m['validation_depth']}")
    for s in g["strategies"]:
        assert c.post("/api/executions", json={"strategy_id": s["id"]}).status_code == 409  # not approved yet
        c.post(f"/api/strategies/{s['id']}/approve").raise_for_status()
        faults = {"fail_primary_extraction": True} if s["strategy_type"] == "balanced" else {}
        ex = c.post("/api/executions", json={"strategy_id": s["id"], "test_faults": faults}).json()
        ex = wait(c, ex["id"])
        print(f"\n== {s['name']} → {ex['status']} ({ex['total_duration_ms']:.0f} ms) confidence={ex['confidence_state']} faults={faults}")
        for n in ex["nodes"]:
            print(f"   {n['status']:>9} {n['key']:<32} {n['component']['id']:<28} {n['duration_ms'] or 0:7.1f}ms {(n['error_message'] or '')[:70]}")
        for rp in ex["replans"]:
            print("   REPLAN:", rp["action"], "-", rp["reason"][:160])
        for v in ex["validations"]:
            print("   VALIDATION:", v["node"], v["result"], v["score"], "-", v["explanation"][:120])
        res = c.get(f"/api/executions/{ex['id']}/result").json()
        if res["result"]:
            print("   report chars:", len(res["result"]["markdown"]))
    print("\noverview:", json.dumps(c.get("/api/analytics/overview").json(), default=str)[:400])
    print("db:", db)
