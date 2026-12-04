import os
import sys
import tempfile
import time
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="neuroroute-test-")
os.environ["NEURO_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["NEURO_UPLOAD_DIR"] = f"{_tmp}/uploads"
for k in (
    "NEURO_ANTHROPIC_API_KEY",
    "NEURO_OPENAI_API_KEY",
    "NEURO_OLLAMA_HOST",
    "NEURO_GEMINI_API_KEY",
    "NEURO_GROQ_API_KEY",
    "NEURO_CLOUDFLARE_ACCOUNT_ID",
    "NEURO_CLOUDFLARE_API_TOKEN",
):
    os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import rate_limiter  # noqa: E402
from app.main import app  # noqa: E402

# Keep the automated test suite deterministic and isolated from live .env credentials.
settings.gemini_api_key = None
settings.groq_api_key = None
settings.cloudflare_account_id = None
settings.cloudflare_api_token = None
settings.anthropic_api_key = None
settings.openai_api_key = None
settings.ollama_host = None

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"
DEMO = ("Analyze an uploaded research paper, extract its main contributions, identify limitations, retrieve supporting evidence from the document, "
        "validate the findings and generate a structured research report.")
TERMINAL = ("completed", "completed_with_warnings", "failed", "cancelled")


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    rate_limiter.reset()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"name": "Test Suite User", "email": "suite@neuroroute.test", "password": "password123"})
        assert r.status_code == 201, r.text
        c.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
        yield c


def wait_for(client, eid, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        ex = client.get(f"/api/executions/{eid}").json()
        if ex["status"] in TERMINAL:
            return ex
        time.sleep(0.1)
    raise TimeoutError(f"execution {eid} did not finish")


def make_request(client, text=DEMO, sample="synthetic_raga_paper.pdf", prefs=None):
    data = {"request_text": text}
    if sample:
        data["sample"] = sample
    if prefs:
        import json
        data["preferences"] = json.dumps(prefs)
    r = client.post("/api/requests", data=data)
    assert r.status_code == 201, r.text
    return r.json()


def plan(client, **kw):
    r = make_request(client, **kw)
    client.post(f"/api/requests/{r['id']}/understand").raise_for_status()
    g = client.post(f"/api/requests/{r['id']}/strategies/generate")
    assert g.status_code == 201, g.text
    return r, g.json()


def run(client, strategy_id, faults=None):
    client.post(f"/api/strategies/{strategy_id}/approve").raise_for_status()
    ex = client.post("/api/executions", json={"strategy_id": strategy_id, "test_faults": faults or {}})
    assert ex.status_code == 201, ex.text
    return wait_for(client, ex.json()["id"])
