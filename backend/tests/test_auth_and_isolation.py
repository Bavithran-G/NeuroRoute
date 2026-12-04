from fastapi.testclient import TestClient

from app.main import app

from .conftest import plan, run


def _new_client() -> TestClient:
    return TestClient(app)


def test_auth_registration_login_logout_and_protection():
    with _new_client() as anon:
        # Private routes reject unauthenticated access
        assert anon.get("/api/requests").status_code == 401
        assert anon.get("/api/executions").status_code == 401
        assert anon.get("/api/analytics/overview").status_code == 401
        assert anon.get("/api/auth/me").status_code == 401

        # Unknown user cannot log in
        r_unknown = anon.post("/api/auth/login", json={"email": "nobody@example.com", "password": "secret123"})
        assert r_unknown.status_code == 401
        assert "Account not found" in r_unknown.json()["error"]["message"]

        # Register new user
        r_reg = anon.post("/api/auth/register", json={"name": "Alice", "email": "alice@example.com", "password": "secret123"})
        assert r_reg.status_code == 201
        tok = r_reg.json()["token"]
        assert r_reg.json()["user"]["email"] == "alice@example.com"

        # Duplicate email rejected
        r_dup = anon.post("/api/auth/register", json={"name": "Alice2", "email": "alice@example.com", "password": "secret123"})
        assert r_dup.status_code == 409

        # Wrong password rejected
        r_bad = anon.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrongpassword"})
        assert r_bad.status_code == 401
        assert "Incorrect password" in r_bad.json()["error"]["message"]

        # Valid login works
        r_ok = anon.post("/api/auth/login", json={"email": "alice@example.com", "password": "secret123"})
        assert r_ok.status_code == 200
        tok2 = r_ok.json()["token"]

        # Authenticated /me works
        assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200

        # Logout invalidates session
        assert anon.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200
        assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {tok2}"}).status_code == 401
        assert anon.get("/api/requests", headers={"Authorization": f"Bearer {tok2}"}).status_code == 401
        # Earlier token still valid until logged out
        assert anon.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 200


def test_strict_user_data_isolation_across_sessions():
    with _new_client() as client_a, _new_client() as client_b:
        ra = client_a.post("/api/auth/register", json={"name": "User A", "email": "usera@example.com", "password": "passwordA"})
        rb = client_b.post("/api/auth/register", json={"name": "User B", "email": "userb@example.com", "password": "passwordB"})
        assert ra.status_code == 201 and rb.status_code == 201
        client_a.headers.update({"Authorization": f"Bearer {ra.json()['token']}"})
        client_b.headers.update({"Authorization": f"Bearer {rb.json()['token']}"})

        # User A creates request, strategies, and runs an execution
        req_a, g_a = plan(client_a)
        sid_a = g_a["strategies"][0]["id"]
        ex_a = run(client_a, sid_a)
        assert ex_a["status"] == "completed"

        # User B sees completely empty workspace & analytics
        assert client_b.get("/api/requests").json() == []
        assert client_b.get("/api/executions").json() == []
        assert client_b.get("/api/analytics/overview").json()["total_executions"] == 0

        # User B cannot access User A's records by ID
        assert client_b.get(f"/api/requests/{req_a['id']}").status_code == 404
        assert client_b.get(f"/api/strategies/{sid_a}").status_code == 404
        assert client_b.get(f"/api/executions/{ex_a['id']}").status_code == 404
        assert client_b.get(f"/api/executions/{ex_a['id']}/result").status_code == 404
        assert client_b.get(f"/api/executions/{ex_a['id']}/trace").status_code == 404
        assert client_b.get(f"/api/executions/{ex_a['id']}/events").status_code == 404

        # User B creates independent records
        req_b, g_b = plan(client_b)
        ex_b = run(client_b, g_b["strategies"][0]["id"])
        assert len(client_b.get("/api/requests").json()) == 1
        assert len(client_b.get("/api/executions").json()) == 1
        assert client_b.get("/api/analytics/overview").json()["total_executions"] == 1
        assert client_a.get(f"/api/requests/{req_b['id']}").status_code == 404
        assert client_a.get(f"/api/executions/{ex_b['id']}").status_code == 404

        # User A logs out and logs back in -> history is preserved and isolated
        client_a.post("/api/auth/logout")
        client_a.headers.pop("Authorization", None)
        relogin = client_a.post("/api/auth/login", json={"email": "usera@example.com", "password": "passwordA"})
        assert relogin.status_code == 200
        client_a.headers.update({"Authorization": f"Bearer {relogin.json()['token']}"})
        reqs_a = client_a.get("/api/requests").json()
        assert len(reqs_a) == 1 and reqs_a[0]["id"] == req_a["id"]
