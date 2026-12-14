from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_login_success_and_failure(client: TestClient) -> None:
    ok = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@demo-prim.local", "password": "DemoUser@2026!"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["access_token"]
    assert "ADMIN" in body["user"]["roles"]

    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@demo-prim.local", "password": "WrongPassword!"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_unauthenticated_blocked(client: TestClient) -> None:
    resp = client.get("/api/v1/clients")
    assert resp.status_code == 401


def test_rbac_role_boundaries(client: TestClient) -> None:
    inv_headers = auth_headers(client, "aarav.mehta@demo-investor.local")
    comp_headers = auth_headers(client, "compliance@demo-prim.local")
    pm_headers = auth_headers(client, "pm@demo-prim.local")

    # Investor cannot access admin users, compliance rules, or audit trail
    assert client.get("/api/v1/admin/users", headers=inv_headers).status_code == 403
    assert client.get("/api/v1/compliance/rules", headers=inv_headers).status_code == 403
    assert client.get("/api/v1/audit-events", headers=inv_headers).status_code == 403

    # Compliance cannot silently alter or submit proposals or convert orders
    assert (
        client.post(
            "/api/v1/instructions/fake-id/convert-orders",
            headers={**comp_headers, "Idempotency-Key": "k-1"},
        ).status_code
        == 403
    )

    # PM cannot create users or run order conversion
    assert (
        client.post(
            "/api/v1/admin/users",
            headers=pm_headers,
            json={
                "email": "x@demo-prim.local",
                "full_name": "X",
                "password": "DemoUser@2026!",
                "roles": ["OPERATIONS"],
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/instructions/fake-id/convert-orders",
            headers={**pm_headers, "Idempotency-Key": "k-2"},
        ).status_code
        == 403
    )


def test_investor_idor_isolation(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")
    priya_headers = auth_headers(client, "priya.nair@demo-investor.local")

    all_clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    priya_client = next(c for c in all_clients if c["client_code"] == "DEMO-CLI-0002")

    priya_portfolios = client.get("/api/v1/portfolios", headers=priya_headers).json()
    assert len(priya_portfolios) == 1
    priya_port_id = priya_portfolios[0]["id"]

    # Aarav cannot retrieve Priya's client profile, KYC, portfolio, holdings, cash ledger, or statements
    assert (
        client.get(f"/api/v1/clients/{priya_client['id']}", headers=aarav_headers).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/clients/{priya_client['id']}/kyc", headers=aarav_headers).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/portfolios/{priya_port_id}", headers=aarav_headers).status_code == 403
    )
    assert (
        client.get(
            f"/api/v1/portfolios/{priya_port_id}/holdings", headers=aarav_headers
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/portfolios/{priya_port_id}/cash-ledger", headers=aarav_headers
        ).status_code
        == 403
    )

    priya_stmts = client.get("/api/v1/statements", headers=priya_headers).json()
    assert len(priya_stmts) >= 1
    assert (
        client.get(
            f"/api/v1/statements/{priya_stmts[0]['id']}/download", headers=aarav_headers
        ).status_code
        == 403
    )
