from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_risk_questionnaire_classification_and_guardrail_enforcement(client: TestClient) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")
    priya_headers = auth_headers(client, "priya.nair@demo-investor.local")

    clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    aarav = next(c for c in clients if c["client_code"] == "DEMO-CLI-0001")
    priya = next(c for c in clients if c["client_code"] == "DEMO-CLI-0002")

    # 1. IDOR check: Priya cannot submit or read Aarav's risk profile
    idor_resp = client.post(
        f"/api/v1/clients/{aarav['id']}/profile",
        headers=priya_headers,
        json={
            "goals": ["CAPITAL_PRESERVATION"],
            "horizon_years": 3,
            "liquidity_need": "HIGH",
            "monthly_income_inr": "100000",
            "monthly_expense_inr": "60000",
            "existing_assets_inr": "2000000",
            "liabilities_inr": "500000",
            "emergency_fund_months": 4,
            "loss_tolerance_pct": "8",
            "experience_years": 1,
        },
    )
    assert idor_resp.status_code == 403

    # 2. Short-horizon / low-loss-tolerance retiree questionnaire -> CONSERVATIVE (60% equity cap, 10% tactical)
    cons_resp = client.post(
        f"/api/v1/clients/{aarav['id']}/profile",
        headers=aarav_headers,
        json={
            "goals": ["CAPITAL_PRESERVATION", "INCOME"],
            "horizon_years": 3,
            "liquidity_need": "HIGH",
            "monthly_income_inr": "150000",
            "monthly_expense_inr": "90000",
            "existing_assets_inr": "5000000",
            "liabilities_inr": "500000",
            "emergency_fund_months": 8,
            "loss_tolerance_pct": "8",
            "experience_years": 2,
            "fixed_income_dominant": True,
        },
    )
    assert cons_resp.status_code == 201, cons_resp.text
    cons_data = cons_resp.json()
    assert cons_data["risk_category"] == "CONSERVATIVE"
    assert float(cons_data["max_equity_pct"]) == 60.0
    assert float(cons_data["max_tactical_etf_pct"]) == 10.0

    # 3. Attempting to build a 90% equity portfolio for CONSERVATIVE Aarav must fail
    insts = {i["code"]: i for i in client.get("/api/v1/instruments", headers=pm_headers).json()}
    cap_fail = client.post(
        "/api/v1/portfolios",
        headers=pm_headers,
        json={
            "client_id": aarav["id"],
            "name": "Over-Equity Test",
            "initial_investment_inr": "2500000.0000",
            "allocations": [
                {"instrument_id": insts["DEMO-MF-EQ-001"]["id"], "target_pct": "90.00"},
                {"instrument_id": insts["DEMO-MF-DEBT-001"]["id"], "target_pct": "10.00"},
            ],
        },
    )
    assert cap_fail.status_code == 422
    assert cap_fail.json()["error"]["code"] == "RISK_PROFILE_EQUITY_CAP_EXCEEDED"

    # 4. Longer-horizon balanced profile -> MODERATELY_CONSERVATIVE (80% equity cap, 20% tactical)
    mod_resp = client.post(
        f"/api/v1/clients/{priya['id']}/profile",
        headers=pm_headers,
        json={
            "goals": ["BALANCED_GROWTH", "WEALTH_GROWTH"],
            "horizon_years": 8,
            "liquidity_need": "LOW",
            "monthly_income_inr": "350000",
            "monthly_expense_inr": "120000",
            "existing_assets_inr": "10000000",
            "liabilities_inr": "1000000",
            "emergency_fund_months": 12,
            "loss_tolerance_pct": "15",
            "experience_years": 6,
            "fixed_income_dominant": False,
        },
    )
    assert mod_resp.status_code == 201, mod_resp.text
    mod_data = mod_resp.json()
    assert mod_data["risk_category"] == "MODERATELY_CONSERVATIVE"
    assert float(mod_data["max_equity_pct"]) == 80.0
    assert float(mod_data["max_tactical_etf_pct"]) == 20.0

    hist_resp = client.get(f"/api/v1/clients/{aarav['id']}/profile-history", headers=aarav_headers)
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 2


def test_risk_questionnaire_conflict_warning_and_tactical_cap(client: TestClient) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    aarav = next(c for c in clients if c["client_code"] == "DEMO-CLI-0001")

    # Invalid negative horizon must fail validation (422)
    bad = client.post(
        f"/api/v1/clients/{aarav['id']}/profile",
        headers=pm_headers,
        json={
            "goals": ["CAPITAL_PRESERVATION"],
            "horizon_years": 0,
            "liquidity_need": "HIGH",
            "monthly_income_inr": "100000",
            "monthly_expense_inr": "50000",
            "existing_assets_inr": "500000",
            "liabilities_inr": "100000",
            "emergency_fund_months": 2,
            "loss_tolerance_pct": "25",
            "experience_years": 5,
        },
    )
    assert bad.status_code == 422

    # High appetite vs low capacity -> conflict warning & CONSERVATIVE guardrail
    conflict = client.post(
        f"/api/v1/clients/{aarav['id']}/profile",
        headers=pm_headers,
        json={
            "goals": ["WEALTH_GROWTH"],
            "horizon_years": 2,
            "liquidity_need": "HIGH",
            "monthly_income_inr": "100000",
            "monthly_expense_inr": "95000",
            "existing_assets_inr": "1000000",
            "liabilities_inr": "800000",
            "emergency_fund_months": 2,
            "loss_tolerance_pct": "30",
            "experience_years": 8,
        },
    )
    assert conflict.status_code == 201, conflict.text
    cdata = conflict.json()
    assert cdata["risk_category"] == "CONSERVATIVE"
    assert any("Conflict" in w for w in cdata["warnings"])

    # Tactical ETF > 10% for CONSERVATIVE must be rejected
    insts = {i["code"]: i for i in client.get("/api/v1/instruments", headers=pm_headers).json()}
    tac_fail = client.post(
        "/api/v1/portfolios",
        headers=pm_headers,
        json={
            "client_id": aarav["id"],
            "name": "Over-Tactical Test",
            "initial_investment_inr": "2500000.0000",
            "allocations": [
                {"instrument_id": insts["DEMO-ETF-MOM-001"]["id"], "target_pct": "25.00"},
                {"instrument_id": insts["DEMO-MF-DEBT-001"]["id"], "target_pct": "75.00"},
            ],
        },
    )
    assert tac_fail.status_code == 422
    assert tac_fail.json()["error"]["code"] == "RISK_PROFILE_TACTICAL_CAP_EXCEEDED"


def test_incremental_proposal_caps_sell_multiple_pending_and_order_revalidation(
    client: TestClient, test_db_session
) -> None:
    from datetime import timedelta
    from decimal import Decimal

    from app.core.database import utc_now
    from app.models.portfolio import InstrumentPrice

    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")

    clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    aarav = next(c for c in clients if c["client_code"] == "DEMO-CLI-0001")
    portfolios = client.get("/api/v1/portfolios", headers=pm_headers).json()
    port1 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0001")
    insts = {i["code"]: i for i in client.get("/api/v1/instruments", headers=pm_headers).json()}

    # Set Aarav to CONSERVATIVE (60% equity cap, 10% tactical cap)
    # Existing settled holdings on PORT-2026-0001: ~50% equity (?15.1L / ?30.2L NAV)
    rp = client.post(
        f"/api/v1/clients/{aarav['id']}/profile",
        headers=pm_headers,
        json={
            "goals": ["CAPITAL_PRESERVATION"],
            "horizon_years": 3,
            "liquidity_need": "HIGH",
            "monthly_income_inr": "150000",
            "monthly_expense_inr": "80000",
            "existing_assets_inr": "5000000",
            "liabilities_inr": "500000",
            "emergency_fund_months": 8,
            "loss_tolerance_pct": "8",
            "experience_years": 2,
            "fixed_income_dominant": True,
        },
    )
    assert rp.status_code == 201

    # 1. Existing ~50% + incremental BUY ?2L equity (total 56.6% <= 60%) -> ACCEPTED
    ok_prop = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Small Equity Top-up Within Cap",
            "rationale": "Incremental equity top-up staying below 60% ceiling.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-ETF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "20.00",
                    "amount_inr": "200000.0000",
                },
                {
                    "instrument_id": insts["DEMO-MF-DEBT-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "80.00",
                    "amount_inr": "800000.0000",
                },
            ],
        },
    )
    assert ok_prop.status_code == 201, ok_prop.text

    # 2. Second pending proposal adding another ?2L equity -> collectively ~63.2% > 60% -> REJECTED
    collective_fail = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Second Pending Equity Top-up",
            "rationale": "Should be blocked when combined with first pending proposal.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-ETF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "100.00",
                    "amount_inr": "200000.0000",
                },
            ],
        },
    )
    assert collective_fail.status_code == 422
    assert collective_fail.json()["error"]["code"] == "RISK_PROFILE_EQUITY_CAP_EXCEEDED"

    # 3. Single incremental top-up exceeding cap (+?5L equity) -> REJECTED
    single_fail = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Large Equity Top-up",
            "rationale": "Exceeds 60% equity cap.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-ETF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "100.00",
                    "amount_inr": "500000.0000",
                },
            ],
        },
    )
    assert single_fail.status_code == 422
    assert single_fail.json()["error"]["code"] == "RISK_PROFILE_EQUITY_CAP_EXCEEDED"

    # 4. SELL reducing equity exposure -> ACCEPTED
    sell_ok = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Trim Core Equity Holding",
            "rationale": "Reduce equity exposure.",
            "is_rebalance": True,
            "lines": [
                {
                    "instrument_id": insts["DEMO-MF-EQ-001"]["id"],
                    "action": "SELL",
                    "target_allocation_pct": "100.00",
                    "amount_inr": "400000.0000",
                },
            ],
        },
    )
    assert sell_ok.status_code == 201, sell_ok.text

    # 5. Approve ok_prop, then tighten equity cap via ComplianceRule or new RiskProfile?
    # Submit & approve ok_prop while valid, then make Tactical ETF fail or tighten rule to verify convert-orders revalidation
    prop_id = ok_prop.json()["id"]
    ver_id = ok_prop.json()["latest_version"]["id"]
    sub = client.post(f"/api/v1/proposals/{prop_id}/submit", headers=pm_headers)
    assert sub.status_code == 200, sub.text
    appr = client.post(
        f"/api/v1/proposals/{prop_id}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": ver_id,
            "decision": "APPROVED",
            "confirmation_text": "I explicitly approve this incremental top-up proposal (Demo).",
        },
    )
    assert appr.status_code == 201, appr.text
    instr_id = appr.json()["id"]

    # Simulate another settled holding or price drop? Here let's directly test missing/invalid holding price fails safely
    bad_px = InstrumentPrice(
        instrument_id=insts["DEMO-MF-EQ-001"]["id"],
        nav_or_price_inr=Decimal("0.0000"),
        source_label="CORRUPT_TEST",
        priced_at=utc_now() + timedelta(minutes=5),
    )
    test_db_session.add(bad_px)
    test_db_session.commit()

    conv_fail = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "test-reval-missing-px"},
    )
    assert conv_fail.status_code == 422
    assert conv_fail.json()["error"]["code"] == "MISSING_HOLDING_PRICE"
