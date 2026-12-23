import json
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.execution import CashLedgerEntry, Holding, Order
from app.models.onboarding import Client, RiskProfile
from app.models.oversight import ComplianceAlert, FeeLedgerEntry, PortfolioAlert, StatementReport
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio
from app.services.audit_service import record_audit_event
from app.services.order_service import get_portfolio_cash_balance


def generate_portfolio_statement(
    db: Session,
    *,
    portfolio_id: str,
    period_label: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> StatementReport:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    client = db.get(Client, portfolio.client_id)

    risk_profile = db.scalar(
        select(RiskProfile)
        .where(RiskProfile.client_id == portfolio.client_id)
        .order_by(RiskProfile.assessed_at.desc())
    )

    holdings = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio.id)).all()
    holding_rows = []
    total_holdings_val = Decimal("0.0000")
    total_cost = Decimal("0.0000")
    for h in holdings:
        if h.units <= 0:
            continue
        inst = db.get(Instrument, h.instrument_id)
        px_row = db.scalar(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == h.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
        )
        cur_px = px_row.nav_or_price_inr if px_row else h.avg_cost_inr
        cur_val = (h.units * cur_px).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        pnl = (cur_val - h.invested_cost_inr).quantize(Decimal("0.0001"))
        total_holdings_val += cur_val
        total_cost += h.invested_cost_inr
        holding_rows.append(
            {
                "instrument_code": inst.code if inst else h.instrument_id,
                "instrument_name": inst.name if inst else "",
                "channel": inst.execution_channel if inst else "",
                "units": str(h.units),
                "avg_cost_inr": str(h.avg_cost_inr),
                "current_price_inr": str(cur_px),
                "current_value_inr": str(cur_val),
                "unrealized_pnl_inr": str(pnl),
            }
        )

    cash_bal = get_portfolio_cash_balance(db, portfolio.id)
    orders = db.scalars(
        select(Order)
        .where(Order.portfolio_id == portfolio.id)
        .order_by(Order.created_at.desc())
        .limit(25)
    ).all()
    fees = db.scalars(
        select(FeeLedgerEntry).where(FeeLedgerEntry.portfolio_id == portfolio.id)
    ).all()
    alerts = db.scalars(
        select(ComplianceAlert).where(ComplianceAlert.portfolio_id == portfolio.id)
    ).all()
    portfolio_alerts = db.scalars(
        select(PortfolioAlert)
        .where(PortfolioAlert.portfolio_id == portfolio.id)
        .order_by(PortfolioAlert.created_at.desc())
    ).all()
    cash_entries = db.scalars(
        select(CashLedgerEntry)
        .where(CashLedgerEntry.portfolio_id == portfolio.id)
        .order_by(CashLedgerEntry.created_at.desc())
        .limit(15)
    ).all()

    summary = {
        "disclaimer": "SYNTHETIC DEMO STATEMENT — NOT FOR TAX, AUDIT, OR REGULATORY FILING USE.",
        "client_code": client.client_code if client else "",
        "client_name": client.full_name if client else "",
        "portfolio_code": portfolio.portfolio_code,
        "portfolio_name": portfolio.name,
        "period_label": period_label,
        "currency": "INR",
        "holdings_value_inr": str(total_holdings_val),
        "cash_balance_inr": str(cash_bal),
        "total_aum_inr": str((total_holdings_val + cash_bal).quantize(Decimal("0.0001"))),
        "invested_cost_inr": str(total_cost),
        "unrealized_pnl_inr": str((total_holdings_val - total_cost).quantize(Decimal("0.0001"))),
        "total_accrued_fees_inr": str(sum((f.amount_inr for f in fees), Decimal("0.0000"))),
        "risk_profile": {
            "risk_category": risk_profile.risk_category if risk_profile else "UNASSESSED",
            "horizon_years": risk_profile.horizon_years if risk_profile else None,
            "expected_return_range": risk_profile.expected_return_range if risk_profile else "",
            "max_equity_pct": str(risk_profile.max_equity_pct) if risk_profile else "60.0000",
            "max_tactical_etf_pct": str(risk_profile.max_tactical_etf_pct)
            if risk_profile
            else "10.0000",
        },
        "risk_monitoring": {
            "high_water_mark_inr": str(portfolio.high_water_mark_inr),
            "current_drawdown_pct": str(portfolio.current_drawdown_pct),
            "volatility_30d_pct": str(portfolio.volatility_30d_pct),
            "benchmark_tracking_error_pct": str(portfolio.benchmark_tracking_error_pct),
            "open_portfolio_alerts": sum(1 for a in portfolio_alerts if a.status == "OPEN"),
            "alerts": [
                {
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "status": a.status,
                    "metric_value": str(a.metric_value),
                    "message": a.message,
                }
                for a in portfolio_alerts[:10]
            ],
        },
        "holdings": holding_rows,
        "recent_orders": [
            {
                "order_code": o.order_code,
                "action": o.action,
                "status": o.status,
                "filled_units": str(o.filled_units),
                "filled_amount_inr": str(o.filled_amount_inr),
                "external_ref": o.mock_external_ref,
            }
            for o in orders
        ],
        "recent_cash_ledger": [
            {
                "entry_type": c.entry_type,
                "amount_inr": str(c.amount_inr),
                "balance_after_inr": str(c.balance_after_inr),
                "description": c.description,
            }
            for c in cash_entries
        ],
        "compliance_exceptions_count": len(alerts),
    }

    count = len(db.scalars(select(StatementReport)).all())
    report = StatementReport(
        report_code=f"STMT-2026-{count + 1:04d}",
        client_id=portfolio.client_id,
        portfolio_id=portfolio.id,
        period_label=period_label,
        summary_json=json.dumps(summary, indent=2),
        generated_by_user_id=actor_user_id,
    )
    db.add(report)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="STATEMENT_GENERATED",
        entity_type="StatementReport",
        entity_id=report.id,
        new_state={"report_code": report.report_code, "portfolio_id": portfolio.id},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(report)
    return report
