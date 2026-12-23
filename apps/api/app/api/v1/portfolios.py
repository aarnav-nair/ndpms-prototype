from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    assert_portfolio_access,
    get_correlation_id,
    get_current_user,
    is_staff,
    require_roles,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models.execution import CashLedgerEntry, Holding, ValuationSnapshot
from app.models.identity import User
from app.models.onboarding import Client, MandateVersion
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio, PortfolioAllocation
from app.schemas.analytics import (
    PortfolioAlertOut,
    PortfolioMomentumResponse,
    PortfolioMonitoringSummaryOut,
    PortfolioReviewCreateRequest,
    PortfolioReviewOut,
    ResolvePortfolioAlertRequest,
)
from app.schemas.portfolio import (
    AllocationOut,
    CashLedgerEntryOut,
    CreatePortfolioRequest,
    HoldingOut,
    PortfolioOut,
    UpdateAllocationsRequest,
    ValuationSnapshotOut,
)
from app.services.audit_service import record_audit_event
from app.services.compliance_service import (
    validate_instruments_and_evaluate_alerts,
    validate_risk_profile_guardrails,
)
from app.services.momentum_service import get_portfolio_momentum, refresh_portfolio_momentum
from app.services.monitoring_service import (
    create_portfolio_review,
    get_portfolio_monitoring_summary,
    resolve_portfolio_alert,
    scan_all_portfolios,
    scan_portfolio_alerts,
)
from app.services.order_service import record_valuation_snapshot

router = APIRouter(prefix="/portfolios", tags=["portfolios"])


def _to_portfolio_out(p: Portfolio) -> PortfolioOut:
    return PortfolioOut(
        id=p.id,
        portfolio_code=p.portfolio_code,
        client_id=p.client_id,
        client_name=p.client.full_name if p.client else "",
        mandate_version_id=p.mandate_version_id,
        name=p.name,
        currency=p.currency,
        initial_investment_inr=p.initial_investment_inr,
        high_water_mark_inr=p.high_water_mark_inr,
        last_value_inr=p.last_value_inr,
        current_drawdown_pct=p.current_drawdown_pct,
        volatility_30d_pct=p.volatility_30d_pct,
        benchmark_tracking_error_pct=p.benchmark_tracking_error_pct,
        last_monitored_at=p.last_monitored_at,
        status=p.status,
        created_at=p.created_at,
        allocations=[
            AllocationOut(
                id=a.id,
                instrument_id=a.instrument_id,
                instrument_code=a.instrument.code if a.instrument else "",
                instrument_name=a.instrument.name if a.instrument else "",
                execution_channel=a.instrument.execution_channel if a.instrument else "",
                target_pct=a.target_pct,
            )
            for a in p.allocations
        ],
    )


def _validate_allocations(
    db: Session, portfolio: Portfolio, client: Client, mandate: MandateVersion, items
) -> list[PortfolioAllocation]:
    total_pct = sum((i.target_pct for i in items), Decimal("0"))
    if abs(total_pct - Decimal("100")) > Decimal("0.01"):
        raise AppError(
            "ALLOCATION_SUM_INVALID",
            f"Target allocation percentages must sum to 100.00% (got {total_pct}%).",
            422,
        )

    seen_ids = set()
    allocs: list[PortfolioAllocation] = []
    compliance_items: list[tuple[Instrument, Decimal, Decimal]] = []

    for item in items:
        if item.instrument_id in seen_ids:
            raise AppError(
                "DUPLICATE_INSTRUMENT", "Duplicate instrument in portfolio allocation.", 422
            )
        seen_ids.add(item.instrument_id)
        inst = db.get(Instrument, item.instrument_id)
        if not inst:
            raise AppError(
                "INSTRUMENT_NOT_FOUND", f"Instrument {item.instrument_id} not found.", 404
            )
        amt = (portfolio.initial_investment_inr * item.target_pct / Decimal("100")).quantize(
            Decimal("0.0001")
        )
        compliance_items.append((inst, amt, item.target_pct))
        allocs.append(
            PortfolioAllocation(
                portfolio_id=portfolio.id,
                instrument_id=inst.id,
                target_pct=item.target_pct.quantize(Decimal("0.0001")),
            )
        )

    validate_instruments_and_evaluate_alerts(
        db, client=client, portfolio=portfolio, mandate=mandate, line_items=compliance_items
    )
    validate_risk_profile_guardrails(
        db,
        client=client,
        pct_items=[(inst, pct) for inst, _amt, pct in compliance_items],
    )
    return allocs


@router.get("", response_model=list[PortfolioOut])
def list_portfolios(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PortfolioOut]:
    stmt = select(Portfolio).order_by(Portfolio.created_at.desc())
    if not is_staff(current_user):
        client = db.scalar(select(Client).where(Client.user_id == current_user.id))
        if not client:
            return []
        stmt = stmt.where(Portfolio.client_id == client.id)
    rows = db.scalars(stmt).all()
    return [_to_portfolio_out(p) for p in rows]


@router.post("", response_model=PortfolioOut, status_code=201)
def create_portfolio(
    payload: CreatePortfolioRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioOut:
    client = db.get(Client, payload.client_id)
    if not client:
        raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
    mandate = db.scalar(
        select(MandateVersion)
        .join(MandateVersion.mandate)
        .where(MandateVersion.mandate.has(client_id=client.id), MandateVersion.status == "ACTIVE")
        .order_by(MandateVersion.version_no.desc())
    )
    if not mandate:
        raise AppError(
            "NO_ACTIVE_MANDATE",
            "Client must have an ACTIVE investment mandate before creating a portfolio.",
            422,
        )

    count = len(db.scalars(select(Portfolio)).all())
    portfolio = Portfolio(
        portfolio_code=f"PORT-2026-{count + 1:04d}",
        client_id=client.id,
        mandate_version_id=mandate.id,
        name=payload.name,
        currency="INR",
        initial_investment_inr=payload.initial_investment_inr.quantize(Decimal("0.0001")),
        status="ACTIVE",
        created_by_user_id=staff.id,
    )
    db.add(portfolio)
    db.flush()

    allocs = _validate_allocations(db, portfolio, client, mandate, payload.allocations)
    for a in allocs:
        db.add(a)

    db.add(
        CashLedgerEntry(
            client_id=client.id,
            portfolio_id=portfolio.id,
            entry_type="DEPOSIT",
            amount_inr=portfolio.initial_investment_inr,
            balance_after_inr=portfolio.initial_investment_inr,
            reference_type="PortfolioFunding",
            reference_id=portfolio.portfolio_code,
            description="Initial synthetic client funding in segregated portfolio cash ledger",
        )
    )
    db.flush()
    record_valuation_snapshot(db, portfolio=portfolio)
    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="PORTFOLIO_CREATED",
        entity_type="Portfolio",
        entity_id=portfolio.id,
        new_state={
            "portfolio_code": portfolio.portfolio_code,
            "initial_investment_inr": str(portfolio.initial_investment_inr),
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(portfolio)
    return _to_portfolio_out(portfolio)


@router.get("/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioOut:
    portfolio = assert_portfolio_access(db, current_user, portfolio_id)
    return _to_portfolio_out(portfolio)


@router.put("/{portfolio_id}/allocations", response_model=PortfolioOut)
def update_allocations(
    portfolio_id: str,
    payload: UpdateAllocationsRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioOut:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    client = db.get(Client, portfolio.client_id)
    mandate = db.get(MandateVersion, portfolio.mandate_version_id)

    for existing in list(portfolio.allocations):
        db.delete(existing)
    db.flush()

    allocs = _validate_allocations(db, portfolio, client, mandate, payload.allocations)
    for a in allocs:
        db.add(a)

    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="PORTFOLIO_ALLOCATIONS_UPDATED",
        entity_type="Portfolio",
        entity_id=portfolio.id,
        new_state={a.instrument_id: str(a.target_pct) for a in allocs},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(portfolio)
    return _to_portfolio_out(portfolio)


@router.get("/{portfolio_id}/holdings", response_model=list[HoldingOut])
def list_holdings(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HoldingOut]:
    assert_portfolio_access(db, current_user, portfolio_id)
    rows = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio_id)).all()
    out: list[HoldingOut] = []
    for h in rows:
        if h.units <= 0:
            continue
        px_row = db.scalar(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == h.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
        )
        cur_px = px_row.nav_or_price_inr if px_row else h.avg_cost_inr
        cur_val = (h.units * cur_px).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        pnl = (cur_val - h.invested_cost_inr).quantize(Decimal("0.0001"))
        ret_pct = (
            (pnl / h.invested_cost_inr * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if h.invested_cost_inr > 0
            else Decimal("0.00")
        )
        out.append(
            HoldingOut(
                id=h.id,
                portfolio_id=h.portfolio_id,
                instrument_id=h.instrument_id,
                instrument_code=h.instrument.code if h.instrument else "",
                instrument_name=h.instrument.name if h.instrument else "",
                execution_channel=h.instrument.execution_channel if h.instrument else "",
                units=h.units,
                avg_cost_inr=h.avg_cost_inr,
                invested_cost_inr=h.invested_cost_inr,
                current_price_inr=cur_px,
                current_value_inr=cur_val,
                unrealized_pnl_inr=pnl,
                absolute_return_pct=ret_pct,
                updated_at=h.updated_at,
            )
        )
    return out


@router.get("/{portfolio_id}/cash-ledger", response_model=list[CashLedgerEntryOut])
def list_cash_ledger(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CashLedgerEntryOut]:
    assert_portfolio_access(db, current_user, portfolio_id)
    rows = db.scalars(
        select(CashLedgerEntry)
        .where(CashLedgerEntry.portfolio_id == portfolio_id)
        .order_by(CashLedgerEntry.created_at.desc(), CashLedgerEntry.id.desc())
    ).all()
    return [CashLedgerEntryOut.model_validate(r) for r in rows]


@router.get("/{portfolio_id}/valuations", response_model=list[ValuationSnapshotOut])
def list_valuations(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ValuationSnapshotOut]:
    assert_portfolio_access(db, current_user, portfolio_id)
    rows = db.scalars(
        select(ValuationSnapshot)
        .where(ValuationSnapshot.portfolio_id == portfolio_id)
        .order_by(ValuationSnapshot.valued_at.desc())
    ).all()
    return [ValuationSnapshotOut.model_validate(r) for r in rows]


@router.post("/monitor/scan", response_model=list[PortfolioMonitoringSummaryOut])
def trigger_all_portfolios_monitoring_scan(
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> list[PortfolioMonitoringSummaryOut]:
    return scan_all_portfolios(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )


@router.get("/{portfolio_id}/monitoring", response_model=PortfolioMonitoringSummaryOut)
def get_monitoring_summary(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioMonitoringSummaryOut:
    assert_portfolio_access(db, current_user, portfolio_id)
    return get_portfolio_monitoring_summary(db, portfolio_id)


@router.post("/{portfolio_id}/monitor", response_model=PortfolioMonitoringSummaryOut)
def run_single_portfolio_monitor(
    portfolio_id: str,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioMonitoringSummaryOut:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    scan_portfolio_alerts(
        db,
        portfolio,
        recompute=True,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    db.commit()
    return get_portfolio_monitoring_summary(db, portfolio_id)


@router.get("/{portfolio_id}/alerts", response_model=list[PortfolioAlertOut])
def list_portfolio_alerts(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PortfolioAlertOut]:
    assert_portfolio_access(db, current_user, portfolio_id)
    return get_portfolio_monitoring_summary(db, portfolio_id).alerts


@router.patch("/{portfolio_id}/alerts/{alert_id}/resolve", response_model=PortfolioAlertOut)
def resolve_portfolio_monitoring_alert(
    portfolio_id: str,
    alert_id: str,
    payload: ResolvePortfolioAlertRequest,
    staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioAlertOut:
    return resolve_portfolio_alert(
        db,
        portfolio_id=portfolio_id,
        alert_id=alert_id,
        resolution_notes=payload.resolution_notes,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )


@router.get("/{portfolio_id}/reviews", response_model=list[PortfolioReviewOut])
def list_portfolio_reviews(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PortfolioReviewOut]:
    assert_portfolio_access(db, current_user, portfolio_id)
    return get_portfolio_monitoring_summary(db, portfolio_id).reviews


@router.post("/{portfolio_id}/reviews", response_model=PortfolioReviewOut, status_code=201)
def add_portfolio_review(
    portfolio_id: str,
    payload: PortfolioReviewCreateRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER", "OPERATIONS", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioReviewOut:
    return create_portfolio_review(
        db,
        portfolio_id=portfolio_id,
        review_cadence=payload.review_cadence,
        period_label=payload.period_label,
        summary_notes=payload.summary_notes,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )


@router.get("/{portfolio_id}/momentum", response_model=PortfolioMomentumResponse)
def get_momentum_signals(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PortfolioMomentumResponse:
    portfolio = assert_portfolio_access(db, current_user, portfolio_id)
    threshold, items = get_portfolio_momentum(db, portfolio.id)
    return PortfolioMomentumResponse(
        portfolio_id=portfolio.id,
        portfolio_code=portfolio.portfolio_code,
        threshold_score=threshold,
        items=items,
    )


@router.post("/{portfolio_id}/momentum/refresh", response_model=PortfolioMomentumResponse)
def refresh_momentum_signals(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> PortfolioMomentumResponse:
    portfolio = assert_portfolio_access(db, current_user, portfolio_id)
    threshold, items = refresh_portfolio_momentum(
        db,
        portfolio_id=portfolio.id,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        correlation_id=correlation_id,
    )
    return PortfolioMomentumResponse(
        portfolio_id=portfolio.id,
        portfolio_code=portfolio.portfolio_code,
        threshold_score=threshold,
        items=items,
    )
