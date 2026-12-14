from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.onboarding import Client, MandateVersion
from app.models.oversight import ComplianceAlert, ComplianceRule
from app.models.portfolio import Instrument, Portfolio


def _get_rule(db: Session, code: str) -> ComplianceRule | None:
    return db.scalar(select(ComplianceRule).where(ComplianceRule.code == code))


def get_rule_decimal(db: Session, code: str, default: Decimal) -> Decimal:
    rule = _get_rule(db, code)
    if rule and rule.is_enabled:
        try:
            return Decimal(rule.threshold_value)
        except Exception:
            return default
    return default


def get_rule_bool(db: Session, code: str, default: bool) -> bool:
    rule = _get_rule(db, code)
    if rule and rule.is_enabled:
        return rule.threshold_value.strip().lower() in {"true", "1", "yes"}
    return default


def validate_instruments_and_evaluate_alerts(
    db: Session,
    *,
    client: Client,
    portfolio: Portfolio,
    mandate: MandateVersion,
    line_items: list[tuple[Instrument, Decimal, Decimal]],
) -> list[ComplianceAlert]:
    """Enforce hard product scope invariants and raise soft prudential alerts where applicable."""
    allow_sif = get_rule_bool(db, "ALLOW_SIF_INSTRUMENTS", False) and mandate.allow_sif
    direct_only = get_rule_bool(db, "DIRECT_PLAN_ONLY", True)
    allowed_channels = {c.strip() for c in mandate.allowed_channels.split(",") if c.strip()}

    total_amount = sum((amt for _, amt, _ in line_items), Decimal("0"))
    associate_amount = Decimal("0")
    alerts: list[ComplianceAlert] = []

    for inst, amt, pct in line_items:
        if not inst.is_active:
            raise AppError("INACTIVE_INSTRUMENT", f"Instrument {inst.code} is inactive.", 422)
        if inst.is_sif and not allow_sif:
            raise AppError(
                "SIF_OUT_OF_SCOPE",
                f"Instrument {inst.code} is an SIF and is disabled in the MF/ETF-only MVP scope.",
                422,
            )
        if (
            direct_only
            and inst.instrument_type in {"MF_DIRECT", "INDEX_FUND_DIRECT"}
            and not inst.is_direct_plan
        ):
            raise AppError(
                "NON_DIRECT_MF_FORBIDDEN",
                f"Instrument {inst.code} is not a Direct Plan (Reg 17(1)(g) / Reg 32).",
                422,
            )
        if inst.execution_channel not in allowed_channels:
            raise AppError(
                "CHANNEL_NOT_IN_MANDATE",
                f"Execution channel {inst.execution_channel} for {inst.code} is outside active mandate.",
                422,
            )
        if pct > mandate.max_single_instrument_pct:
            alerts.append(
                _upsert_or_create_alert(
                    db,
                    rule_code="MAX_SINGLE_INSTRUMENT_PCT",
                    client_id=client.id,
                    portfolio_id=portfolio.id,
                    severity="WARNING",
                    message=(
                        f"{inst.code} allocation ({pct}%) exceeds mandate single-instrument cap "
                        f"({mandate.max_single_instrument_pct}%)."
                    ),
                )
            )
        if inst.is_associate_amc:
            associate_amount += amt

    min_inv = get_rule_decimal(db, "MIN_CLIENT_INVESTMENT_INR", mandate.min_investment_inr)
    if portfolio.initial_investment_inr < min_inv and not client.is_accredited_investor:
        alerts.append(
            _upsert_or_create_alert(
                db,
                rule_code="MIN_CLIENT_INVESTMENT_INR",
                client_id=client.id,
                portfolio_id=portfolio.id,
                severity="HIGH",
                message=(
                    f"Portfolio initial investment ₹{portfolio.initial_investment_inr} is below configured "
                    f"PRIM threshold ₹{min_inv} (Reg 33(1))."
                ),
            )
        )

    max_assoc_pct = min(
        get_rule_decimal(db, "MAX_ASSOCIATE_AMC_PCT", Decimal("25.0000")),
        mandate.max_associate_amc_pct,
    )
    if total_amount > 0 and associate_amount > 0:
        assoc_pct = (associate_amount / total_amount * Decimal("100")).quantize(Decimal("0.01"))
        if assoc_pct > max_assoc_pct:
            alerts.append(
                _upsert_or_create_alert(
                    db,
                    rule_code="MAX_ASSOCIATE_AMC_PCT",
                    client_id=client.id,
                    portfolio_id=portfolio.id,
                    severity="HIGH",
                    message=(
                        f"Associate AMC exposure ({assoc_pct}%) exceeds configured prudential cap "
                        f"({max_assoc_pct}%, PR 59/2026 / Reg 15(1)(c))."
                    ),
                )
            )

    return alerts


def _upsert_or_create_alert(
    db: Session,
    *,
    rule_code: str,
    client_id: str,
    portfolio_id: str,
    severity: str,
    message: str,
) -> ComplianceAlert:
    rule = _get_rule(db, rule_code)
    if not rule:
        rule = ComplianceRule(
            code=rule_code,
            name=rule_code.replace("_", " ").title(),
            threshold_value="25.00",
            source_citation="Configured Demo Prudential Rule",
            is_enabled=True,
        )
        db.add(rule)
        db.flush()

    alert = ComplianceAlert(
        rule_code=rule_code,
        client_id=client_id,
        portfolio_id=portfolio_id,
        severity=severity,
        status="OPEN",
        message=message,
    )
    db.add(alert)
    return alert
