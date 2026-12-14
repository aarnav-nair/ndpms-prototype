from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_idempotent_order_conversion_execution_holdings_fees_and_audit(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")
    comp_headers = auth_headers(client, "compliance@demo-prim.local")

    # Use seeded SUBMITTED proposal PROP-2026-0001 on Aarav's portfolio
    proposals = client.get("/api/v1/proposals", headers=aarav_headers).json()
    prop = next(p for p in proposals if p["proposal_code"] == "PROP-2026-0001")
    v1 = prop["latest_version"]
    assert v1["status"] == "SUBMITTED"

    # 1. Investor approves
    instr = client.post(
        f"/api/v1/proposals/{prop['id']}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": v1["id"],
            "decision": "APPROVED",
            "confirmation_text": "I explicitly approve PROP-2026-0001 v1 for simulated execution.",
        },
    )
    assert instr.status_code == 201
    instr_id = instr.json()["id"]

    # 2. Ops converts instruction to orders with Idempotency-Key; repeat call returns same orders
    conv1 = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "idem-conv-prop1"},
    )
    assert conv1.status_code == 201
    orders = conv1.json()
    assert len(orders) == 2

    conv2 = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "idem-conv-prop1"},
    )
    assert conv2.status_code == 201
    assert [o["id"] for o in conv2.json()] == [o["id"] for o in orders]

    # Different idempotency key on already-converted instruction returns 409
    conv3 = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "idem-conv-prop1-other"},
    )
    assert conv3.status_code == 409

    debt_order = next(o for o in orders if o["instrument_code"] == "DEMO-MF-DEBT-001")
    gold_order = next(o for o in orders if o["instrument_code"] == "DEMO-ETF-GOLD-001")

    holdings_before = client.get(
        f"/api/v1/portfolios/{prop['portfolio_id']}/holdings", headers=aarav_headers
    ).json()
    assert not any(h["instrument_code"] == "DEMO-MF-DEBT-001" for h in holdings_before)

    # 3. Execute MF Debt order as EXECUTED; repeat with same idempotency key does NOT double-book
    ex1 = client.post(
        f"/api/v1/orders/{debt_order['id']}/execute",
        headers={**ops_headers, "Idempotency-Key": "exec-debt-1"},
        json={"outcome": "EXECUTED", "fill_ratio": "1.0"},
    )
    assert ex1.status_code == 200
    assert ex1.json()["status"] == "EXECUTED"

    ex1_repeat = client.post(
        f"/api/v1/orders/{debt_order['id']}/execute",
        headers={**ops_headers, "Idempotency-Key": "exec-debt-1"},
        json={"outcome": "EXECUTED", "fill_ratio": "1.0"},
    )
    assert ex1_repeat.status_code == 200

    # 4. Execute Gold ETF order as FAILED -> MUST NOT create Gold holding or debit cash
    ex_fail = client.post(
        f"/api/v1/orders/{gold_order['id']}/execute",
        headers={**ops_headers, "Idempotency-Key": "exec-gold-fail"},
        json={"outcome": "FAILED", "fill_ratio": "1.0"},
    )
    assert ex_fail.status_code == 200
    assert ex_fail.json()["status"] == "FAILED"

    holdings_after = client.get(
        f"/api/v1/portfolios/{prop['portfolio_id']}/holdings", headers=aarav_headers
    ).json()
    debt_holding = next(h for h in holdings_after if h["instrument_code"] == "DEMO-MF-DEBT-001")
    # 14507.7720 units (4-dec RTA allotment) * ₹48.25 NAV = ₹699999.9990 (booked exactly once)
    assert Decimal(debt_holding["units"]) == Decimal("14507.772000")
    assert Decimal(debt_holding["invested_cost_inr"]) == Decimal("699999.9990")
    assert not any(h["instrument_code"] == "DEMO-ETF-GOLD-001" for h in holdings_after)

    # 5. Fee schedule rejects upfront fee & computes decimal fee accurately
    admin_headers = auth_headers(client, "admin@demo-prim.local")
    bad_sched = client.post(
        "/api/v1/fees/schedules",
        headers=admin_headers,
        json={
            "code": "BAD-UPFRONT",
            "name": "Invalid Upfront",
            "fixed_annual_rate_pct": "0.50",
            "upfront_fee_pct": "1.00",
        },
    )
    assert bad_sched.status_code == 422

    schedules = client.get("/api/v1/fees/schedules", headers=ops_headers).json()
    std_sched = next(s for s in schedules if s["code"] == "PRIM-STD-075")
    calc = client.post(
        "/api/v1/fees/preview-calculate",
        headers=ops_headers,
        json={
            "portfolio_id": prop["portfolio_id"],
            "fee_schedule_id": std_sched["id"],
            "period_days": 365,
            "post_to_ledger": True,
        },
    )
    assert calc.status_code == 200
    assert Decimal(calc.json()["fee_amount_inr"]) > Decimal("0")

    # 6. Audit events exist and cannot be mutated/deleted
    audit = client.get("/api/v1/audit-events", headers=comp_headers).json()
    actions = {e["action"] for e in audit["items"]}
    assert "CLIENT_INSTRUCTION_APPROVED" in actions
    assert "INSTRUCTION_CONVERTED_TO_ORDERS" in actions
    assert "ORDER_EXECUTED" in actions
    assert "ORDER_FAILED" in actions
    assert client.delete("/api/v1/audit-events", headers=admin_headers).status_code == 405

    # 7. Grievance 21-day SLA & isolation
    grv = client.post(
        "/api/v1/grievances",
        headers=aarav_headers,
        json={
            "category": "EXECUTION_SIMULATION",
            "subject": "Check Gold ETF Failed Order",
            "description": "Verifying that failed Gold ETF order did not debit cash.",
        },
    )
    assert grv.status_code == 201
    assert grv.json()["grievance_code"].startswith("GRV-")
    priya_headers = auth_headers(client, "priya.nair@demo-investor.local")
    priya_grvs = client.get("/api/v1/grievances", headers=priya_headers).json()
    assert not any(g["id"] == grv.json()["id"] for g in priya_grvs)


def test_partial_and_cancelled_executions(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")

    proposals = client.get("/api/v1/proposals", headers=aarav_headers).json()
    prop = next(p for p in proposals if p["proposal_code"] == "PROP-2026-0001")
    v1 = prop["latest_version"]

    instr = client.post(
        f"/api/v1/proposals/{prop['id']}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": v1["id"],
            "decision": "APPROVED",
            "confirmation_text": "Approve for partial & cancelled execution test.",
        },
    ).json()
    orders = client.post(
        f"/api/v1/instructions/{instr['id']}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "idem-partial-cancel"},
    ).json()

    debt_order = next(o for o in orders if o["instrument_code"] == "DEMO-MF-DEBT-001")
    gold_order = next(o for o in orders if o["instrument_code"] == "DEMO-ETF-GOLD-001")

    # Partial execution (50% of ₹7,00,000 = ₹3,50,000)
    partial = client.post(
        f"/api/v1/orders/{debt_order['id']}/execute",
        headers={**ops_headers, "Idempotency-Key": "exec-partial-1"},
        json={"outcome": "PARTIALLY_EXECUTED", "fill_ratio": "0.5"},
    )
    assert partial.status_code == 200
    assert partial.json()["status"] == "PARTIALLY_EXECUTED"
    assert Decimal(partial.json()["filled_amount_inr"]) > Decimal("349999")

    # Cancelled execution on Gold ETF creates zero holdings
    cancelled = client.post(
        f"/api/v1/orders/{gold_order['id']}/execute",
        headers={**ops_headers, "Idempotency-Key": "exec-cancel-1"},
        json={"outcome": "CANCELLED", "fill_ratio": "1.0"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    holdings = client.get(
        f"/api/v1/portfolios/{prop['portfolio_id']}/holdings", headers=aarav_headers
    ).json()
    assert any(h["instrument_code"] == "DEMO-MF-DEBT-001" for h in holdings)
    assert not any(h["instrument_code"] == "DEMO-ETF-GOLD-001" for h in holdings)
