import json
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.models.onboarding import Client, RiskProfile
from app.schemas.analytics import RiskProfileAssessmentOut, RiskQuestionnaireRequest
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_decimal


def _clamp_int(val: float, low: int = 1, high: int = 100) -> int:
    return max(low, min(high, int(round(val))))


def assess_risk_questionnaire(
    db: Session,
    *,
    client: Client,
    payload: RiskQuestionnaireRequest,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> RiskProfileAssessmentOut:
    min_cons_horizon = int(get_rule_decimal(db, "RISK_CONSERVATIVE_MAX_HORIZON_YRS", Decimal("5")))
    cons_max_eq = get_rule_decimal(db, "RISK_CONSERVATIVE_MAX_EQUITY_PCT", Decimal("60.0000"))
    modcon_max_eq = get_rule_decimal(db, "RISK_MODCON_MAX_EQUITY_PCT", Decimal("80.0000"))
    cons_max_tac = get_rule_decimal(db, "RISK_CONSERVATIVE_MAX_TACTICAL_PCT", Decimal("10.0000"))
    modcon_max_tac = get_rule_decimal(db, "RISK_MODCON_MAX_TACTICAL_PCT", Decimal("20.0000"))

    # 1. Compute Risk Capacity (objective financial ability to absorb drawdowns)
    capacity = 20.0
    if payload.horizon_years >= 7:
        capacity += 30.0
    elif payload.horizon_years >= min_cons_horizon:
        capacity += 20.0
    elif payload.horizon_years >= 3:
        capacity += 10.0

    if payload.emergency_fund_months >= 9:
        capacity += 20.0
    elif payload.emergency_fund_months >= 6:
        capacity += 14.0
    elif payload.emergency_fund_months >= 3:
        capacity += 6.0

    if payload.monthly_income_inr > 0:
        savings_ratio = float(
            (payload.monthly_income_inr - payload.monthly_expense_inr) / payload.monthly_income_inr
        )
        if savings_ratio >= 0.35:
            capacity += 15.0
        elif savings_ratio >= 0.15:
            capacity += 8.0

    if payload.existing_assets_inr > 0:
        debt_ratio = float(payload.liabilities_inr / payload.existing_assets_inr)
        if debt_ratio <= 0.20:
            capacity += 15.0
        elif debt_ratio <= 0.50:
            capacity += 8.0
    capacity_score = _clamp_int(capacity)

    # 2. Compute Risk Appetite (behavioral / experience willingness)
    appetite = 15.0
    loss_tol = float(payload.loss_tolerance_pct)
    if loss_tol >= 20.0:
        appetite += 35.0
    elif loss_tol >= 12.0:
        appetite += 22.0
    elif loss_tol >= 8.0:
        appetite += 10.0

    if payload.experience_years >= 7:
        appetite += 22.0
    elif payload.experience_years >= 3:
        appetite += 14.0
    elif payload.experience_years >= 1:
        appetite += 6.0

    if payload.liquidity_need == "LOW":
        appetite += 15.0
    elif payload.liquidity_need == "MODERATE":
        appetite += 8.0

    normalized_goals = [g.upper().strip() for g in payload.goals]
    if "WEALTH_GROWTH" in normalized_goals or "GROWTH" in normalized_goals:
        appetite += 13.0
    elif "BALANCED_GROWTH" in normalized_goals:
        appetite += 8.0
    elif "CAPITAL_PRESERVATION" in normalized_goals or "INCOME" in normalized_goals:
        appetite += 2.0
    appetite_score = _clamp_int(appetite)

    composite_score = _clamp_int(0.55 * capacity_score + 0.45 * appetite_score)

    warnings: list[str] = []
    if payload.emergency_fund_months < 6:
        warnings.append(
            "Emergency reserve below 6 months; elevated liquidity buffer recommended before tactical equity."
        )
    if appetite_score - capacity_score >= 20:
        warnings.append(
            "Capacity-Appetite Conflict: Risk appetite exceeds objective capacity (horizon/liquidity); guardrails anchored to capacity."
        )
    if payload.monthly_expense_inr > payload.monthly_income_inr and payload.monthly_income_inr > 0:
        warnings.append(
            "Monthly expenses exceed stated monthly income; prioritize capital stability."
        )

    # Archetype classification: Conservative vs Moderately Conservative
    if (
        payload.horizon_years < min_cons_horizon
        or payload.loss_tolerance_pct <= Decimal("10.00")
        or payload.fixed_income_dominant
        or payload.liquidity_need == "HIGH"
        or composite_score < 55
        or capacity_score < 50
    ):
        risk_category = "CONSERVATIVE"
        expected_range = "5-7% p.a. (illustrative non-guaranteed scenario)"
        max_eq = cons_max_eq.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        max_tac = cons_max_tac.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        guardrail_notes = (
            f"Conservative Mandate Guardrails: Equity <= {max_eq:.0f}%, "
            f"Tactical Momentum ETF <= {max_tac:.0f}%. Focus on broad-market index & short-duration debt."
        )
    else:
        risk_category = "MODERATELY_CONSERVATIVE"
        expected_range = "7-9% p.a. (illustrative non-guaranteed scenario)"
        max_eq = modcon_max_eq.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        max_tac = modcon_max_tac.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        guardrail_notes = (
            f"Moderately Conservative Guardrails: Equity <= {max_eq:.0f}%, "
            f"Tactical Momentum ETF <= {max_tac:.0f}%. Balanced core equity + controlled tactical allocation."
        )

    rp = RiskProfile(
        client_id=client.id,
        score=composite_score,
        risk_category=risk_category,
        horizon_years=payload.horizon_years,
        investment_objective=payload.investment_objective,
        liquidity_need=payload.liquidity_need,
        goals_json=json.dumps(normalized_goals),
        monthly_income_inr=payload.monthly_income_inr,
        monthly_expense_inr=payload.monthly_expense_inr,
        existing_assets_inr=payload.existing_assets_inr,
        liabilities_inr=payload.liabilities_inr,
        emergency_fund_months=payload.emergency_fund_months,
        loss_tolerance_pct=payload.loss_tolerance_pct,
        experience_years=payload.experience_years,
        risk_capacity_score=capacity_score,
        risk_appetite_score=appetite_score,
        expected_return_range=expected_range,
        max_equity_pct=max_eq,
        max_tactical_etf_pct=max_tac,
        guardrail_notes=guardrail_notes,
        questionnaire_json=json.dumps(
            {
                "fixed_income_dominant": payload.fixed_income_dominant,
                "warnings": warnings,
            }
        ),
        assessed_by_user_id=actor_user_id,
        assessed_at=utc_now(),
    )
    db.add(rp)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="RISK_PROFILE_QUESTIONNAIRE_ASSESSED",
        entity_type="RiskProfile",
        entity_id=rp.id,
        new_state={
            "client_id": client.id,
            "risk_category": risk_category,
            "score": composite_score,
            "capacity": capacity_score,
            "appetite": appetite_score,
            "max_equity_pct": str(max_eq),
            "max_tactical_etf_pct": str(max_tac),
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(rp)

    return RiskProfileAssessmentOut(
        id=rp.id,
        client_id=rp.client_id,
        score=rp.score,
        risk_category=rp.risk_category,
        horizon_years=rp.horizon_years,
        investment_objective=rp.investment_objective,
        liquidity_need=rp.liquidity_need,
        goals=normalized_goals,
        monthly_income_inr=rp.monthly_income_inr,
        monthly_expense_inr=rp.monthly_expense_inr,
        existing_assets_inr=rp.existing_assets_inr,
        liabilities_inr=rp.liabilities_inr,
        emergency_fund_months=rp.emergency_fund_months,
        loss_tolerance_pct=rp.loss_tolerance_pct,
        experience_years=rp.experience_years,
        risk_capacity_score=rp.risk_capacity_score,
        risk_appetite_score=rp.risk_appetite_score,
        expected_return_range=rp.expected_return_range,
        max_equity_pct=rp.max_equity_pct,
        max_tactical_etf_pct=rp.max_tactical_etf_pct,
        guardrail_notes=rp.guardrail_notes,
        warnings=warnings,
        assessed_at=rp.assessed_at,
    )


def list_risk_profile_history(db: Session, client_id: str) -> list[RiskProfile]:
    return list(
        db.scalars(
            select(RiskProfile)
            .where(RiskProfile.client_id == client_id)
            .order_by(RiskProfile.assessed_at.desc())
        ).all()
    )
