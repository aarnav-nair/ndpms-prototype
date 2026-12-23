from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.execution import CashLedgerEntry, Holding, Order
from app.models.instruction import ProposalVersion
from app.models.onboarding import Client, MandateVersion, RiskProfile
from app.models.oversight import ComplianceAlert, ComplianceRule
from app.models.portfolio import (
    EtfScorecard,
    EtfUniverseDetail,
    Instrument,
    InstrumentPrice,
    Portfolio,
)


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


def _is_equity_instrument(db: Session, inst: Instrument) -> bool:
    detail = db.scalar(select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == inst.id))
    if detail:
        return detail.asset_class.upper() == "EQUITY"
    cat = inst.product_category.lower()
    if any(k in cat for k in ("debt", "liquid", "gold", "commodity", "bond", "gilt")):
        return False
    return any(k in cat for k in ("equity", "index", "cap", "nifty", "sensex", "flexi", "momentum"))


def _is_tactical_instrument(db: Session, inst: Instrument) -> bool:
    detail = db.scalar(select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == inst.id))
    if detail and detail.is_tactical_momentum:
        return True
    return "momentum" in inst.product_category.lower() or "tactical" in inst.name.lower()


def validate_risk_profile_guardrails(
    db: Session,
    *,
    client: Client,
    pct_items: list[tuple[Instrument, Decimal]],
) -> None:
    if not get_rule_bool(db, "ENFORCE_RISK_PROFILE_CAPS", True):
        return
    rp = db.scalar(
        select(RiskProfile)
        .where(RiskProfile.client_id == client.id)
        .order_by(RiskProfile.assessed_at.desc())
    )
    if not rp or rp.risk_category not in {"CONSERVATIVE", "MODERATELY_CONSERVATIVE"}:
        return

    equity_pct = Decimal("0.0000")
    tactical_pct = Decimal("0.0000")
    for inst, pct in pct_items:
        if _is_equity_instrument(db, inst):
            equity_pct += pct
        if _is_tactical_instrument(db, inst):
            tactical_pct += pct

    if equity_pct > rp.max_equity_pct:
        raise AppError(
            "RISK_PROFILE_EQUITY_CAP_EXCEEDED",
            (
                f"Equity allocation ({equity_pct:.2f}%) exceeds client {rp.risk_category} "
                f"risk profile ceiling ({rp.max_equity_pct:.2f}%)."
            ),
            422,
        )
    if tactical_pct > rp.max_tactical_etf_pct:
        raise AppError(
            "RISK_PROFILE_TACTICAL_CAP_EXCEEDED",
            (
                f"Tactical/Momentum ETF allocation ({tactical_pct:.2f}%) exceeds client "
                f"{rp.risk_category} guardrail ({rp.max_tactical_etf_pct:.2f}%)."
            ),
            422,
        )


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
    enforce_etf_screening = get_rule_bool(db, "ENFORCE_ETF_EXCLUSION_GATE", True)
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
        if enforce_etf_screening and inst.instrument_type == "ETF":
            scorecard = db.scalar(select(EtfScorecard).where(EtfScorecard.instrument_id == inst.id))
            if scorecard and scorecard.is_excluded:
                raise AppError(
                    "ETF_EXCLUDED_BY_SCREENING",
                    f"Instrument {inst.code} failed ETF due-diligence screening: {scorecard.rationale_summary}",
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
        assoc_pct = (associate_amount / total_amount * Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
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


def validate_portfolio_exposure_guardrails(
    db: Session,
    *,
    client: Client,
    portfolio: Portfolio,
    proposed_lines: list[tuple[Instrument, str, Decimal]],
    exclude_proposal_version_id: str | None = None,
) -> None:
    """Enforce client RiskProfile equity & tactical caps across settled holdings,
    unconverted pending/approved proposals, unsettled CREATED orders, and proposed lines.
    """
    if not get_rule_bool(db, "ENFORCE_RISK_PROFILE_CAPS", True):
        return
    rp = db.scalar(
        select(RiskProfile)
        .where(RiskProfile.client_id == client.id)
        .order_by(RiskProfile.assessed_at.desc())
    )
    if not rp or rp.risk_category not in {"CONSERVATIVE", "MODERATELY_CONSERVATIVE"}:
        return

    # 1. Settled holdings value (fail safely if any held instrument lacks a valid price)
    exposure_by_inst: dict[str, Decimal] = {}
    holdings_val = Decimal("0.0000")
    holdings = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio.id)).all()
    for h in holdings:
        if h.units <= 0:
            continue
        px_row = db.scalar(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == h.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
        )
        if not px_row or px_row.nav_or_price_inr <= 0:
            raise AppError(
                "MISSING_HOLDING_PRICE",
                f"Cannot verify portfolio risk caps: missing or invalid price for held instrument {h.instrument_id}.",
                422,
            )
        val = (h.units * px_row.nav_or_price_inr).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        exposure_by_inst[h.instrument_id] = (
            exposure_by_inst.get(h.instrument_id, Decimal("0.0000")) + val
        )
        holdings_val += val

    last_cash = db.scalar(
        select(CashLedgerEntry)
        .where(CashLedgerEntry.portfolio_id == portfolio.id)
        .order_by(CashLedgerEntry.created_at.desc(), CashLedgerEntry.id.desc())
    )
    cash_bal = last_cash.balance_after_inr if last_cash else Decimal("0.0000")
    total_nav = holdings_val + cash_bal
    if total_nav <= Decimal("0.0000"):
        total_nav = portfolio.initial_investment_inr or Decimal("0.0000")
    if total_nav <= Decimal("0.0000"):
        raise AppError(
            "INVALID_PORTFOLIO_NAV",
            "Cannot validate risk caps on a portfolio with zero or negative NAV.",
            422,
        )

    # 2. Unconverted pending/approved proposals (avoid double-counting already-converted orders)
    open_versions = db.scalars(
        select(ProposalVersion)
        .join(ProposalVersion.proposal)
        .where(
            ProposalVersion.proposal.has(portfolio_id=portfolio.id),
            ProposalVersion.status.in_(["DRAFT", "SUBMITTED", "APPROVED"]),
        )
    ).all()
    for pv in open_versions:
        if exclude_proposal_version_id and pv.id == exclude_proposal_version_id:
            continue
        if any(instr.orders for instr in pv.instructions):
            continue
        for ln in pv.lines:
            delta = ln.amount_inr if ln.action == "BUY" else -ln.amount_inr
            exposure_by_inst[ln.instrument_id] = (
                exposure_by_inst.get(ln.instrument_id, Decimal("0.0000")) + delta
            )

    # 3. Unsettled CREATED orders (already-settled orders are reflected in Holding)
    open_orders = db.scalars(
        select(Order).where(Order.portfolio_id == portfolio.id, Order.status == "CREATED")
    ).all()
    for o in open_orders:
        delta = o.ordered_amount_inr if o.action == "BUY" else -o.ordered_amount_inr
        exposure_by_inst[o.instrument_id] = (
            exposure_by_inst.get(o.instrument_id, Decimal("0.0000")) + delta
        )

    # 4. Proposed lines
    for inst, action, amt in proposed_lines:
        if amt <= 0:
            raise AppError(
                "INVALID_LINE_AMOUNT", f"Proposed amount for {inst.code} must be positive.", 422
            )
        delta = amt if action == "BUY" else -amt
        exposure_by_inst[inst.id] = exposure_by_inst.get(inst.id, Decimal("0.0000")) + delta

    # 5. Aggregate projected equity & tactical ETF exposure (clamped >= 0 per instrument)
    equity_val = Decimal("0.0000")
    tactical_val = Decimal("0.0000")
    for inst_id, raw_val in exposure_by_inst.items():
        net_val = max(Decimal("0.0000"), raw_val)
        if net_val <= 0:
            continue
        inst = db.get(Instrument, inst_id)
        if not inst:
            raise AppError("INSTRUMENT_NOT_FOUND", f"Instrument {inst_id} not found.", 422)
        if _is_equity_instrument(db, inst):
            equity_val += net_val
        if _is_tactical_instrument(db, inst):
            tactical_val += net_val

    equity_pct = (equity_val / total_nav * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    tactical_pct = (tactical_val / total_nav * Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    if equity_pct > rp.max_equity_pct:
        raise AppError(
            "RISK_PROFILE_EQUITY_CAP_EXCEEDED",
            (
                f"Projected portfolio equity exposure ({equity_pct:.2f}%) exceeds client "
                f"{rp.risk_category} risk profile ceiling ({rp.max_equity_pct:.2f}%)."
            ),
            422,
        )
    if tactical_pct > rp.max_tactical_etf_pct:
        raise AppError(
            "RISK_PROFILE_TACTICAL_CAP_EXCEEDED",
            (
                f"Projected tactical/momentum ETF exposure ({tactical_pct:.2f}%) exceeds client "
                f"{rp.risk_category} guardrail ({rp.max_tactical_etf_pct:.2f}%)."
            ),
            422,
        )
