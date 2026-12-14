from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.execution import ValuationSnapshot
from app.models.oversight import FeeCalculation, FeeLedgerEntry, FeeSchedule
from app.models.portfolio import Portfolio
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_decimal


def create_fee_schedule(
    db: Session,
    *,
    code: str,
    name: str,
    fixed_annual_rate_pct: Decimal,
    performance_fee_pct: Decimal,
    upfront_fee_pct: Decimal,
    exit_load_pct: Decimal,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> FeeSchedule:
    if upfront_fee_pct > Decimal("0"):
        raise AppError(
            "UPFRONT_FEE_PROHIBITED",
            "Upfront fees are prohibited under Regulation 15(3)(b) of SEBI (Portfolio Managers) Regulations, 2026.",
            422,
        )

    max_fixed_cap = get_rule_decimal(db, "MAX_PRIM_FIXED_FEE_PCT", Decimal("1.0000"))
    if fixed_annual_rate_pct > max_fixed_cap:
        raise AppError(
            "FIXED_FEE_EXCEEDS_CONFIGURED_CAP",
            f"Fixed annual fee ({fixed_annual_rate_pct}%) exceeds configured PRIM cap ({max_fixed_cap}%).",
            422,
        )

    schedule = FeeSchedule(
        code=code,
        name=name,
        fixed_annual_rate_pct=fixed_annual_rate_pct.quantize(Decimal("0.0001")),
        performance_fee_pct=performance_fee_pct.quantize(Decimal("0.0001")),
        upfront_fee_pct=Decimal("0.0000"),
        exit_load_pct=exit_load_pct.quantize(Decimal("0.0001")),
        notes=notes,
    )
    db.add(schedule)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="FEE_SCHEDULE_CREATED",
        entity_type="FeeSchedule",
        entity_id=schedule.id,
        new_state={"code": code, "fixed_annual_rate_pct": str(fixed_annual_rate_pct)},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(schedule)
    return schedule


def calculate_and_optionally_post_fee(
    db: Session,
    *,
    portfolio_id: str,
    fee_schedule_id: str,
    period_days: int,
    post_to_ledger: bool,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> FeeCalculation:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    schedule = db.get(FeeSchedule, fee_schedule_id)
    if not schedule:
        raise AppError("FEE_SCHEDULE_NOT_FOUND", "Fee schedule not found.", 404)

    latest_snap = db.scalar(
        select(ValuationSnapshot)
        .where(ValuationSnapshot.portfolio_id == portfolio.id)
        .order_by(ValuationSnapshot.valued_at.desc())
    )
    aum_basis = latest_snap.total_aum_inr if latest_snap else portfolio.initial_investment_inr

    rate_fraction = schedule.fixed_annual_rate_pct / Decimal("100")
    day_fraction = Decimal(period_days) / Decimal("365")
    fee_amount = (aum_basis * rate_fraction * day_fraction).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    formula_text = (
        f"₹{aum_basis} × {schedule.fixed_annual_rate_pct}% × ({period_days} / 365) = ₹{fee_amount} "
        "(Demo calculation; GST & circular verification excluded)"
    )

    calc = FeeCalculation(
        client_id=portfolio.client_id,
        portfolio_id=portfolio.id,
        fee_schedule_id=schedule.id,
        aum_basis_inr=aum_basis,
        rate_pct=schedule.fixed_annual_rate_pct,
        period_days=period_days,
        formula_text=formula_text,
        fee_amount_inr=fee_amount,
    )
    db.add(calc)
    db.flush()

    if post_to_ledger:
        entry = FeeLedgerEntry(
            client_id=portfolio.client_id,
            portfolio_id=portfolio.id,
            fee_calculation_id=calc.id,
            status="ACCRUED",
            amount_inr=fee_amount,
        )
        db.add(entry)
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="FEE_LEDGER_POSTED",
            entity_type="FeeCalculation",
            entity_id=calc.id,
            new_state={"fee_amount_inr": str(fee_amount), "aum_basis_inr": str(aum_basis)},
            correlation_id=correlation_id,
        )

    db.commit()
    db.refresh(calc)
    return calc
