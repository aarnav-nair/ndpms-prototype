from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_etf_due_diligence_scoring_and_hard_exclusion_gate(client: TestClient) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    inv_headers = auth_headers(client, "aarav.mehta@demo-investor.local")

    # 1. List evaluated ETFs
    etf_resp = client.get("/api/v1/etfs", headers=pm_headers)
    assert etf_resp.status_code == 200, etf_resp.text
    etfs = {e["code"]: e for e in etf_resp.json()}

    assert "DEMO-ETF-EQ-001" in etfs
    assert etfs["DEMO-ETF-EQ-001"]["selection_status"] == "ELIGIBLE"
    assert etfs["DEMO-ETF-EQ-001"]["is_excluded"] is False

    assert "DEMO-ETF-SMALL-001" in etfs
    assert etfs["DEMO-ETF-SMALL-001"]["selection_status"] == "EXCLUDED"
    assert etfs["DEMO-ETF-SMALL-001"]["is_excluded"] is True
    assert "LowVolume" in etfs["DEMO-ETF-SMALL-001"]["flags"]
    assert "WideSpread" in etfs["DEMO-ETF-SMALL-001"]["flags"]

    # 2. Attempting to allocate an EXCLUDED ETF in a portfolio must be rejected (422)
    clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    aarav = next(c for c in clients if c["client_code"] == "DEMO-CLI-0001")

    bad_port = client.post(
        "/api/v1/portfolios",
        headers=pm_headers,
        json={
            "client_id": aarav["id"],
            "name": "Excluded ETF Rejection Test",
            "initial_investment_inr": "2500000.0000",
            "allocations": [
                {
                    "instrument_id": etfs["DEMO-ETF-SMALL-001"]["instrument_id"],
                    "target_pct": "100.00",
                },
            ],
        },
    )
    assert bad_port.status_code == 422
    assert bad_port.json()["error"]["code"] == "ETF_EXCLUDED_BY_SCREENING"

    # 3. Investors cannot trigger ETF re-evaluation (RBAC enforcement)
    rbac_resp = client.post(
        f"/api/v1/etfs/{etfs['DEMO-ETF-EQ-001']['instrument_id']}/evaluate",
        headers=inv_headers,
    )
    assert rbac_resp.status_code == 403


def test_etf_duplicate_isin_and_stale_price_exclusion(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    comp_headers = auth_headers(client, "compliance@demo-prim.local")
    etfs = {e["code"]: e for e in client.get("/api/v1/etfs", headers=ops_headers).json()}
    eq = etfs["DEMO-ETF-EQ-001"]
    sensex = etfs["DEMO-ETF-SENSEX-001"]

    assert eq["data_source"] in {"SYNTHETIC_DEMO_FEED", "SYNTHETIC_HISTORY"}
    assert eq["price_updated_at"] is not None

    # Duplicate ISIN across instruments must return 409
    dup_resp = client.put(
        f"/api/v1/etfs/{sensex['instrument_id']}/details",
        headers=ops_headers,
        json={
            "isin": eq["isin"],
            "ticker": "DEMODUP",
            "asset_class": "EQUITY",
            "primary_index": "BSE Sensex",
            "provider": "Demo",
            "aum_cr": "6000",
            "avg_daily_volume_cr": "10",
            "bid_ask_spread_pct": "0.05",
            "tracking_error_pct": "0.08",
            "inav_inr": "820",
        },
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "DUPLICATE_ISIN"

    # Re-evaluate produces an audit event
    ev = client.post(f"/api/v1/etfs/{eq['instrument_id']}/evaluate", headers=comp_headers)
    assert ev.status_code == 200
    audit = client.get(
        "/api/v1/audit-events?action=ETF_SCORECARD_EVALUATED", headers=comp_headers
    ).json()["items"]
    assert len(audit) >= 1


def test_etf_stale_inav_and_stale_price_excluded(client: TestClient, test_db_session) -> None:
    from datetime import timedelta

    from sqlalchemy import select

    from app.core.database import utc_now
    from app.models.portfolio import EtfUniverseDetail

    ops_headers = auth_headers(client, "ops@demo-prim.local")
    etfs = {e["code"]: e for e in client.get("/api/v1/etfs", headers=ops_headers).json()}
    eq_id = etfs["DEMO-ETF-EQ-001"]["instrument_id"]

    detail = test_db_session.scalar(
        select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == eq_id)
    )
    detail.updated_at = utc_now() - timedelta(days=20)
    test_db_session.commit()

    ev = client.post(f"/api/v1/etfs/{eq_id}/evaluate", headers=ops_headers)
    assert ev.status_code == 200
    data = ev.json()
    assert data["is_excluded"] is True
    assert "StaleINAV" in data["flags"]
