from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_portfolio_drawdown_monitoring_alerts_reviews_and_statements(client: TestClient) -> None:
    comp_headers = auth_headers(client, "compliance@demo-prim.local")
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    priya_headers = auth_headers(client, "priya.nair@demo-investor.local")

    portfolios = client.get("/api/v1/portfolios", headers=pm_headers).json()
    port2 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0002")

    # 1. Seeded PORT-2026-0002 has a simulated 12.09% drawdown alert
    mon_resp = client.get(f"/api/v1/portfolios/{port2['id']}/monitoring", headers=priya_headers)
    assert mon_resp.status_code == 200, mon_resp.text
    mon = mon_resp.json()
    assert float(mon["current_drawdown_pct"]) > 10.0
    open_alerts = [a for a in mon["alerts"] if a["status"] == "OPEN"]
    assert len(open_alerts) >= 1

    # 2. Investor cannot resolve alert (RBAC)
    inv_resolve = client.patch(
        f"/api/v1/portfolios/{port2['id']}/alerts/{open_alerts[0]['id']}/resolve",
        headers=priya_headers,
        json={"resolution_notes": "Attempt by investor"},
    )
    assert inv_resolve.status_code == 403

    # 3. Compliance resolves alert
    comp_resolve = client.patch(
        f"/api/v1/portfolios/{port2['id']}/alerts/{open_alerts[0]['id']}/resolve",
        headers=comp_headers,
        json={"resolution_notes": "Reviewed drawdown; market-wide pullback, no auto-trade."},
    )
    assert comp_resolve.status_code == 200
    assert comp_resolve.json()["status"] == "CLOSED"

    # 4. Log monthly internal review
    rev_resp = client.post(
        f"/api/v1/portfolios/{port2['id']}/reviews",
        headers=pm_headers,
        json={
            "review_cadence": "MONTHLY_INTERNAL",
            "period_label": "Jan 2027 (Internal)",
            "summary_notes": "Monthly review completed; drawdown monitored without auto-trading.",
        },
    )
    assert rev_resp.status_code == 201
    assert rev_resp.json()["review_cadence"] == "MONTHLY_INTERNAL"

    # 5. Quarterly statement includes risk profile & monitoring metrics
    stmt_resp = client.post(
        "/api/v1/statements/generate",
        headers=ops_headers,
        json={"portfolio_id": port2["id"], "period_label": "Q4 FY2026-27 (Demo)"},
    )
    assert stmt_resp.status_code == 201
    summary_text = stmt_resp.json()["summary_json"]
    assert "risk_monitoring" in summary_text
    assert "high_water_mark_inr" in summary_text


def test_cash_flow_adjusted_drawdown_ignores_new_deposit(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    portfolios = client.get("/api/v1/portfolios", headers=pm_headers).json()
    port2 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0002")

    before = client.get(f"/api/v1/portfolios/{port2['id']}/monitoring", headers=pm_headers).json()
    dd_before = float(before["current_drawdown_pct"])
    hwm_before = float(before["high_water_mark_inr"])

    # Deposit ?5,00,000 into PORT-2026-0002; cash-flow-adjusted drawdown & HWM must stay intact
    dep = client.post(
        f"/api/v1/clients/{port2['client_id']}/cash-deposits",
        headers=ops_headers,
        json={
            "portfolio_id": port2["id"],
            "amount_inr": "500000.0000",
            "description": "Cash-flow-adjusted drawdown test deposit",
        },
    )
    assert dep.status_code == 201, dep.text

    after = client.post(f"/api/v1/portfolios/{port2['id']}/monitor", headers=pm_headers).json()
    assert abs(float(after["high_water_mark_inr"]) - hwm_before) < 0.01
    assert abs(float(after["current_drawdown_pct"]) - dd_before) < 0.01


def test_drawdown_withdrawal_market_loss_duplicate_and_out_of_order_snapshots(
    test_db_session,
) -> None:
    from datetime import timedelta
    from decimal import Decimal

    from sqlalchemy import select

    from app.core.database import utc_now
    from app.models.execution import CashLedgerEntry, ValuationSnapshot
    from app.models.portfolio import Portfolio
    from app.services.monitoring_service import recompute_portfolio_metrics

    port2 = test_db_session.scalar(
        select(Portfolio).where(Portfolio.portfolio_code == "PORT-2026-0002")
    )
    assert port2 is not None

    # Reset port2 to clean ?40L baseline with 0% drawdown
    t0 = utc_now() + timedelta(days=1)
    port2.high_water_mark_inr = Decimal("4000000.0000")
    port2.last_value_inr = Decimal("4000000.0000")
    port2.current_drawdown_pct = Decimal("0.0000")
    test_db_session.flush()

    # 1. Withdrawal of ?10L with zero investment loss -> adjusted value stays ?40L -> 0% drawdown
    test_db_session.add(
        CashLedgerEntry(
            client_id=port2.client_id,
            portfolio_id=port2.id,
            entry_type="WITHDRAWAL",
            amount_inr=Decimal("-1000000.0000"),
            balance_after_inr=Decimal("3000000.0000"),
            reference_type="TestWithdrawal",
            reference_id="WD-001",
            description="Test withdrawal",
            created_at=t0 + timedelta(days=1),
        )
    )
    test_db_session.flush()
    recompute_portfolio_metrics(test_db_session, port2)
    assert float(port2.high_water_mark_inr) == 4000000.0
    assert float(port2.current_drawdown_pct) == 0.0

    # 2. Genuine market gain (+?4L on ?30L -> ?34L cash/val; adjusted = 34 - (-10) = 44L -> HWM rises to ?44L)
    test_db_session.add(
        ValuationSnapshot(
            client_id=port2.client_id,
            portfolio_id=port2.id,
            holdings_value_inr=Decimal("400000.0000"),
            cash_balance_inr=Decimal("3000000.0000"),
            total_aum_inr=Decimal("3400000.0000"),
            invested_cost_inr=Decimal("0.0000"),
            unrealized_pnl_inr=Decimal("400000.0000"),
            valued_at=t0 + timedelta(days=2),
        )
    )
    # Duplicate & out-of-order snapshot at t0 + 2 days
    test_db_session.add(
        ValuationSnapshot(
            client_id=port2.client_id,
            portfolio_id=port2.id,
            holdings_value_inr=Decimal("400000.0000"),
            cash_balance_inr=Decimal("3000000.0000"),
            total_aum_inr=Decimal("3400000.0000"),
            invested_cost_inr=Decimal("0.0000"),
            unrealized_pnl_inr=Decimal("400000.0000"),
            valued_at=t0 + timedelta(days=2),
        )
    )
    test_db_session.flush()
    recompute_portfolio_metrics(test_db_session, port2)
    assert float(port2.high_water_mark_inr) == 4400000.0

    # 3. Deposit ?5L at exact valuation timestamp -> net_flows = -10L + 5L = -5L; current_val = 35L -> adj = 40L -> drawdown from 44L = 9.0909%
    t3 = t0 + timedelta(days=3)
    test_db_session.add(
        CashLedgerEntry(
            client_id=port2.client_id,
            portfolio_id=port2.id,
            entry_type="DEPOSIT",
            amount_inr=Decimal("500000.0000"),
            balance_after_inr=Decimal("3500000.0000"),
            reference_type="TestDeposit",
            reference_id="DEP-002",
            description="Test deposit",
            created_at=t3,
        )
    )
    test_db_session.add(
        ValuationSnapshot(
            client_id=port2.client_id,
            portfolio_id=port2.id,
            holdings_value_inr=Decimal("0.0000"),
            cash_balance_inr=Decimal("3500000.0000"),
            total_aum_inr=Decimal("3500000.0000"),
            invested_cost_inr=Decimal("0.0000"),
            unrealized_pnl_inr=Decimal("0.0000"),
            valued_at=t3,
        )
    )
    test_db_session.flush()
    recompute_portfolio_metrics(test_db_session, port2)
    assert float(port2.high_water_mark_inr) == 4400000.0
    assert abs(float(port2.current_drawdown_pct) - 9.0909) < 0.05
