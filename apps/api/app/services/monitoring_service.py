import math
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AppError
from app.models.execution import CashLedgerEntry, Holding, ValuationSnapshot
from app.models.identity import Role, User, UserRole
from app.models.onboarding import Client
from app.models.oversight import NotificationEvent, PortfolioAlert, PortfolioReviewLog
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio
from app.schemas.analytics import (
    PortfolioAlertOut,
    PortfolioMonitoringSummaryOut,
    PortfolioReviewOut,
)
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_decimal


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _quant4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _current_portfolio_value(db: Session, portfolio: Portfolio) -> Decimal:
    holdings = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio.id)).all()
    holdings_val = Decimal("0.0000")
    for h in holdings:
        if h.units <= 0:
            continue
        latest_price = db.scalar(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == h.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
        )
        px = latest_price.nav_or_price_inr if latest_price else h.avg_cost_inr
        holdings_val += _quant4(h.units * px)

    last_cash = db.scalar(
        select(CashLedgerEntry)
        .where(CashLedgerEntry.portfolio_id == portfolio.id)
        .order_by(CashLedgerEntry.created_at.desc(), CashLedgerEntry.id.desc())
    )
    cash_bal = last_cash.balance_after_inr if last_cash else Decimal("0.0000")
    total = _quant4(holdings_val + cash_bal)
    if total == Decimal("0.0000") and portfolio.last_value_inr > 0:
        return portfolio.last_value_inr
    return total


def _compute_30d_vol_and_te(db: Session, portfolio: Portfolio) -> tuple[Decimal, Decimal]:
    allocs = portfolio.allocations
    if not allocs:
        return Decimal("0.0000"), Decimal("0.0000")

    benchmark_inst = db.scalar(select(Instrument).where(Instrument.code == "DEMO-ETF-EQ-001"))
    bench_prices = (
        db.scalars(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == benchmark_inst.id)
            .order_by(InstrumentPrice.priced_at.desc())
            .limit(31)
        ).all()
        if benchmark_inst
        else []
    )
    bench_prices = list(reversed(bench_prices))

    inst_series: list[tuple[Decimal, list[float]]] = []
    for a in allocs:
        rows = db.scalars(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == a.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
            .limit(31)
        ).all()
        rows = list(reversed(rows))
        if len(rows) >= 5:
            inst_series.append(
                (a.target_pct / Decimal("100"), [float(r.nav_or_price_inr) for r in rows])
            )

    if not inst_series:
        return Decimal("0.0000"), Decimal("0.0000")

    min_len = min(len(s[1]) for s in inst_series)
    if min_len < 5:
        return Decimal("0.0000"), Decimal("0.0000")

    port_returns: list[float] = []
    for i in range(1, min_len):
        daily_r = 0.0
        for weight, prices in inst_series:
            prev_p = prices[i - 1]
            cur_p = prices[i]
            if prev_p > 0:
                daily_r += float(weight) * ((cur_p - prev_p) / prev_p)
        port_returns.append(daily_r)

    if len(port_returns) < 2:
        return Decimal("0.0000"), Decimal("0.0000")

    mean_r = sum(port_returns) / len(port_returns)
    var_r = sum((r - mean_r) ** 2 for r in port_returns) / (len(port_returns) - 1)
    ann_vol_pct = math.sqrt(var_r) * math.sqrt(252.0) * 100.0

    te_pct = 0.0
    if len(bench_prices) >= min_len:
        bench_vals = [float(b.nav_or_price_inr) for b in bench_prices[-min_len:]]
        active_returns: list[float] = []
        for i in range(1, min_len):
            bp0, bp1 = bench_vals[i - 1], bench_vals[i]
            b_ret = ((bp1 - bp0) / bp0) if bp0 > 0 else 0.0
            active_returns.append(port_returns[i - 1] - b_ret)
        if len(active_returns) >= 2:
            mean_ar = sum(active_returns) / len(active_returns)
            var_ar = sum((r - mean_ar) ** 2 for r in active_returns) / (len(active_returns) - 1)
            te_pct = math.sqrt(var_ar) * math.sqrt(252.0) * 100.0

    return _quant4(Decimal(str(round(ann_vol_pct, 4)))), _quant4(Decimal(str(round(te_pct, 4))))


def _net_external_cash_flows(db: Session, portfolio: Portfolio) -> Decimal:
    """Sum post-inception external cash flows (deposits - withdrawals) excluding initial funding."""
    flow_rows = db.scalars(
        select(CashLedgerEntry)
        .where(
            CashLedgerEntry.portfolio_id == portfolio.id,
            CashLedgerEntry.entry_type.in_(["DEPOSIT", "WITHDRAWAL"]),
        )
        .order_by(CashLedgerEntry.created_at.asc(), CashLedgerEntry.id.asc())
    ).all()
    if not flow_rows:
        return Decimal("0.0000")
    total_net = sum((r.amount_inr for r in flow_rows), Decimal("0.0000"))
    return _quant4(total_net - (portfolio.initial_investment_inr or Decimal("0.0000")))


def recompute_portfolio_metrics(db: Session, portfolio: Portfolio) -> Portfolio:
    current_val = _current_portfolio_value(db, portfolio)
    net_flows = _net_external_cash_flows(db, portfolio)
    adjusted_current_val = max(Decimal("0.0000"), _quant4(current_val - net_flows))

    snaps = db.scalars(
        select(ValuationSnapshot)
        .where(ValuationSnapshot.portfolio_id == portfolio.id)
        .order_by(ValuationSnapshot.valued_at.asc())
    ).all()
    flow_rows = db.scalars(
        select(CashLedgerEntry)
        .where(
            CashLedgerEntry.portfolio_id == portfolio.id,
            CashLedgerEntry.entry_type.in_(["DEPOSIT", "WITHDRAWAL"]),
        )
        .order_by(CashLedgerEntry.created_at.asc())
    ).all()

    max_snap_adj = Decimal("0.0000")
    for s in snaps:
        snap_flows = sum(
            (r.amount_inr for r in flow_rows if _as_utc(r.created_at) <= _as_utc(s.valued_at)),
            Decimal("0.0000"),
        )
        post_init = (
            _quant4(snap_flows - (portfolio.initial_investment_inr or Decimal("0.0000")))
            if flow_rows
            else Decimal("0.0000")
        )
        adj_snap = max(Decimal("0.0000"), _quant4(s.total_aum_inr - post_init))
        if adj_snap > max_snap_adj:
            max_snap_adj = adj_snap

    hwm = max(
        portfolio.high_water_mark_inr or Decimal("0.0000"),
        max_snap_adj,
        adjusted_current_val,
    )
    if hwm > 0:
        drawdown_pct = _quant4(
            max(Decimal("0.0000"), (hwm - adjusted_current_val) / hwm * Decimal("100"))
        )
    else:
        drawdown_pct = Decimal("0.0000")

    vol_pct, te_pct = _compute_30d_vol_and_te(db, portfolio)

    portfolio.high_water_mark_inr = _quant4(hwm)
    portfolio.last_value_inr = _quant4(current_val)
    portfolio.current_drawdown_pct = drawdown_pct
    portfolio.volatility_30d_pct = vol_pct
    portfolio.benchmark_tracking_error_pct = te_pct
    portfolio.last_monitored_at = utc_now()
    db.flush()
    return portfolio


def _upsert_portfolio_alert(
    db: Session,
    *,
    portfolio: Portfolio,
    alert_type: str,
    severity: str,
    metric_value: Decimal,
    threshold_value: Decimal,
    message: str,
    trigger_notifications: bool,
) -> PortfolioAlert:
    existing = db.scalar(
        select(PortfolioAlert).where(
            PortfolioAlert.portfolio_id == portfolio.id,
            PortfolioAlert.alert_type == alert_type,
            PortfolioAlert.severity == severity,
            PortfolioAlert.status == "OPEN",
        )
    )
    if existing:
        existing.metric_value = metric_value
        existing.threshold_value = threshold_value
        existing.message = message
        db.flush()
        return existing

    alert = PortfolioAlert(
        portfolio_id=portfolio.id,
        client_id=portfolio.client_id,
        alert_type=alert_type,
        severity=severity,
        metric_value=metric_value,
        threshold_value=threshold_value,
        status="OPEN",
        message=message,
    )
    db.add(alert)
    db.flush()

    if trigger_notifications:
        staff_users = db.scalars(
            select(User)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(Role.name.in_(["COMPLIANCE", "OPERATIONS", "PORTFOLIO_MANAGER"]))
            .distinct()
        ).all()
        for su in staff_users:
            db.add(
                NotificationEvent(
                    recipient_user_id=su.id,
                    title=f"Portfolio {alert_type} Alert ({severity}): {portfolio.portfolio_code}",
                    body=f"{message} Zero automated trades placed; human review required.",
                )
            )
    return alert


def scan_portfolio_alerts(
    db: Session,
    portfolio: Portfolio,
    *,
    recompute: bool = True,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    correlation_id: str = "",
) -> list[PortfolioAlert]:
    if recompute:
        recompute_portfolio_metrics(db, portfolio)

    review_thresh = get_rule_decimal(db, "MONITOR_DRAWDOWN_REVIEW_PCT", Decimal("10.0000"))
    high_risk_thresh = get_rule_decimal(db, "MONITOR_DRAWDOWN_HIGH_RISK_PCT", Decimal("20.0000"))
    vol_thresh = get_rule_decimal(db, "MONITOR_VOLATILITY_ALERT_PCT", Decimal("22.0000"))

    created_or_updated: list[PortfolioAlert] = []
    dd = portfolio.current_drawdown_pct
    if dd >= high_risk_thresh:
        created_or_updated.append(
            _upsert_portfolio_alert(
                db,
                portfolio=portfolio,
                alert_type="DRAWDOWN",
                severity="HIGH",
                metric_value=dd,
                threshold_value=high_risk_thresh,
                message=(
                    f"High-risk drawdown of {dd:.2f}% from HWM ₹{portfolio.high_water_mark_inr:,.2f} "
                    f"(threshold {high_risk_thresh:.2f}%). Manager & compliance review required."
                ),
                trigger_notifications=True,
            )
        )
    elif dd >= review_thresh:
        created_or_updated.append(
            _upsert_portfolio_alert(
                db,
                portfolio=portfolio,
                alert_type="DRAWDOWN",
                severity="REVIEW_REQUIRED",
                metric_value=dd,
                threshold_value=review_thresh,
                message=(
                    f"Review required: {dd:.2f}% drawdown from HWM ₹{portfolio.high_water_mark_inr:,.2f} "
                    f"(threshold {review_thresh:.2f}%). Non-discretionary review needed."
                ),
                trigger_notifications=True,
            )
        )

    vol = portfolio.volatility_30d_pct
    if vol >= vol_thresh:
        created_or_updated.append(
            _upsert_portfolio_alert(
                db,
                portfolio=portfolio,
                alert_type="VOLATILITY",
                severity="REVIEW_REQUIRED",
                metric_value=vol,
                threshold_value=vol_thresh,
                message=(
                    f"30-day annualized portfolio volatility {vol:.2f}% exceeds {vol_thresh:.2f}% policy threshold."
                ),
                trigger_notifications=True,
            )
        )

    if actor_user_id and actor_role:
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="PORTFOLIO_MONITORING_SCANNED",
            entity_type="Portfolio",
            entity_id=portfolio.id,
            new_state={
                "last_value_inr": str(portfolio.last_value_inr),
                "high_water_mark_inr": str(portfolio.high_water_mark_inr),
                "current_drawdown_pct": str(portfolio.current_drawdown_pct),
                "alerts_triggered": len(created_or_updated),
            },
            correlation_id=correlation_id,
        )
    return created_or_updated


def scan_all_portfolios(
    db: Session,
    *,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> list[PortfolioMonitoringSummaryOut]:
    portfolios = db.scalars(select(Portfolio).where(Portfolio.status == "ACTIVE")).all()
    for p in portfolios:
        scan_portfolio_alerts(
            db,
            p,
            recompute=True,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            correlation_id=correlation_id,
        )
    db.commit()
    return [get_portfolio_monitoring_summary(db, p.id) for p in portfolios]


def resolve_portfolio_alert(
    db: Session,
    *,
    portfolio_id: str,
    alert_id: str,
    resolution_notes: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> PortfolioAlertOut:
    alert = db.get(PortfolioAlert, alert_id)
    if not alert or alert.portfolio_id != portfolio_id:
        raise AppError("PORTFOLIO_ALERT_NOT_FOUND", "Portfolio alert not found.", 404)
    if alert.status == "CLOSED":
        raise AppError("ALERT_ALREADY_CLOSED", "Portfolio alert is already resolved.", 409)

    alert.status = "CLOSED"
    alert.resolution_notes = resolution_notes
    alert.resolved_by_user_id = actor_user_id
    alert.resolved_at = utc_now()
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="PORTFOLIO_ALERT_RESOLVED",
        entity_type="PortfolioAlert",
        entity_id=alert.id,
        previous_state="OPEN",
        new_state={"status": "CLOSED", "notes": resolution_notes},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(alert)
    portfolio = db.get(Portfolio, alert.portfolio_id)
    client = db.get(Client, alert.client_id)
    return PortfolioAlertOut(
        id=alert.id,
        portfolio_id=alert.portfolio_id,
        portfolio_code=portfolio.portfolio_code if portfolio else "",
        client_id=alert.client_id,
        client_name=client.full_name if client else "",
        alert_type=alert.alert_type,
        severity=alert.severity,
        metric_value=alert.metric_value,
        threshold_value=alert.threshold_value,
        status=alert.status,
        message=alert.message,
        resolution_notes=alert.resolution_notes,
        resolved_by_user_id=alert.resolved_by_user_id,
        created_at=alert.created_at,
        resolved_at=alert.resolved_at,
    )


def create_portfolio_review(
    db: Session,
    *,
    portfolio_id: str,
    review_cadence: str,
    period_label: str,
    summary_notes: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> PortfolioReviewOut:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    recompute_portfolio_metrics(db, portfolio)

    base = portfolio.initial_investment_inr or Decimal("1.0000")
    ret_pct = _quant4((portfolio.last_value_inr - base) / base * Decimal("100"))

    review = PortfolioReviewLog(
        portfolio_id=portfolio.id,
        client_id=portfolio.client_id,
        review_cadence=review_cadence,
        period_label=period_label,
        portfolio_return_pct=ret_pct,
        drawdown_pct=portfolio.current_drawdown_pct,
        summary_notes=summary_notes,
        reviewer_user_id=actor_user_id,
    )
    db.add(review)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="PORTFOLIO_REVIEW_LOGGED",
        entity_type="PortfolioReviewLog",
        entity_id=review.id,
        new_state={
            "portfolio_id": portfolio.id,
            "cadence": review_cadence,
            "period_label": period_label,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(review)
    return PortfolioReviewOut.model_validate(review)


def get_portfolio_monitoring_summary(
    db: Session, portfolio_id: str
) -> PortfolioMonitoringSummaryOut:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    client = db.get(Client, portfolio.client_id)

    review_thresh = get_rule_decimal(db, "MONITOR_DRAWDOWN_REVIEW_PCT", Decimal("10.0000"))
    high_risk_thresh = get_rule_decimal(db, "MONITOR_DRAWDOWN_HIGH_RISK_PCT", Decimal("20.0000"))

    alerts = db.scalars(
        select(PortfolioAlert)
        .where(PortfolioAlert.portfolio_id == portfolio.id)
        .order_by(PortfolioAlert.created_at.desc())
    ).all()
    reviews = db.scalars(
        select(PortfolioReviewLog)
        .where(PortfolioReviewLog.portfolio_id == portfolio.id)
        .order_by(PortfolioReviewLog.created_at.desc())
    ).all()

    alert_outs = [
        PortfolioAlertOut(
            id=a.id,
            portfolio_id=a.portfolio_id,
            portfolio_code=portfolio.portfolio_code,
            client_id=a.client_id,
            client_name=client.full_name if client else "",
            alert_type=a.alert_type,
            severity=a.severity,
            metric_value=a.metric_value,
            threshold_value=a.threshold_value,
            status=a.status,
            message=a.message,
            resolution_notes=a.resolution_notes,
            resolved_by_user_id=a.resolved_by_user_id,
            created_at=a.created_at,
            resolved_at=a.resolved_at,
        )
        for a in alerts
    ]

    return PortfolioMonitoringSummaryOut(
        portfolio_id=portfolio.id,
        portfolio_code=portfolio.portfolio_code,
        client_id=portfolio.client_id,
        client_name=client.full_name if client else "",
        high_water_mark_inr=portfolio.high_water_mark_inr,
        last_value_inr=portfolio.last_value_inr,
        current_drawdown_pct=portfolio.current_drawdown_pct,
        volatility_30d_pct=portfolio.volatility_30d_pct,
        benchmark_tracking_error_pct=portfolio.benchmark_tracking_error_pct,
        review_threshold_pct=review_thresh,
        high_risk_threshold_pct=high_risk_thresh,
        open_alerts_count=sum(1 for a in alerts if a.status == "OPEN"),
        last_monitored_at=portfolio.last_monitored_at,
        alerts=alert_outs,
        reviews=[PortfolioReviewOut.model_validate(r) for r in reviews],
    )
