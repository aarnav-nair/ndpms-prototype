import json
from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    assert_client_access,
    assert_portfolio_access,
    get_correlation_id,
    get_current_user,
    get_user_client,
    is_staff,
    require_roles,
)
from app.core.database import get_db, utc_now
from app.core.exceptions import AppError
from app.models.execution import Order, ValuationSnapshot
from app.models.identity import User
from app.models.instruction import ClientInstruction, Proposal, ProposalVersion
from app.models.onboarding import Client
from app.models.oversight import (
    AuditEvent,
    ComplianceAlert,
    ComplianceRule,
    FeeCalculation,
    FeeLedgerEntry,
    FeeSchedule,
    Grievance,
    GrievanceEvent,
    NotificationEvent,
    PortfolioAlert,
    PortfolioReviewLog,
    StatementReport,
)
from app.models.portfolio import Portfolio
from app.schemas.analytics import PortfolioAlertOut, PortfolioReviewOut
from app.schemas.common import PaginatedResponse
from app.schemas.oversight import (
    AddGrievanceEventRequest,
    AuditEventOut,
    ComplianceAlertOut,
    ComplianceRuleOut,
    CreateFeeScheduleRequest,
    CreateGrievanceRequest,
    FeeCalculationOut,
    FeeLedgerEntryOut,
    FeePreviewRequest,
    FeeScheduleOut,
    GenerateStatementRequest,
    GrievanceOut,
    StatementReportOut,
    UpdateComplianceAlertRequest,
    UpdateComplianceRuleRequest,
)
from app.services import fee_service, statement_service
from app.services.audit_service import record_audit_event

router = APIRouter(tags=["fees-compliance-grievances-reports-audit"])


@router.get("/dashboard/summary")
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if is_staff(current_user):
        clients = db.scalars(select(Client)).all()
        portfolios = db.scalars(select(Portfolio)).all()
        pending_proposals = db.scalars(
            select(ProposalVersion).where(ProposalVersion.status == "SUBMITTED")
        ).all()
        ready_instructions = [
            i
            for i in db.scalars(
                select(ClientInstruction).where(ClientInstruction.status == "APPROVED")
            ).all()
            if not i.orders
        ]
        orders = db.scalars(select(Order)).all()
        open_alerts = db.scalars(
            select(ComplianceAlert).where(ComplianceAlert.status == "OPEN")
        ).all()
        open_grievances = db.scalars(select(Grievance).where(Grievance.status != "CLOSED")).all()

        total_aum = Decimal("0.0000")
        for p in portfolios:
            snap = db.scalar(
                select(ValuationSnapshot)
                .where(ValuationSnapshot.portfolio_id == p.id)
                .order_by(ValuationSnapshot.valued_at.desc())
            )
            total_aum += snap.total_aum_inr if snap else p.initial_investment_inr

        return {
            "mode": "OPERATIONS_CONSOLE",
            "synthetic_disclaimer": "SYNTHETIC DEMO DATA — NOT SEBI-APPROVED OR PRODUCTION-READY.",
            "clients_count": len(clients),
            "portfolios_count": len(portfolios),
            "total_simulated_aum_inr": str(total_aum),
            "pending_investor_approvals": len(pending_proposals),
            "approved_instructions_awaiting_orders": len(ready_instructions),
            "open_orders_count": sum(1 for o in orders if o.status == "CREATED"),
            "executed_orders_count": sum(
                1 for o in orders if o.status in {"EXECUTED", "PARTIALLY_EXECUTED"}
            ),
            "open_compliance_alerts": len(open_alerts),
            "open_portfolio_alerts": len(
                db.scalars(select(PortfolioAlert).where(PortfolioAlert.status == "OPEN")).all()
            ),
            "open_grievances": len(open_grievances),
        }

    client = get_user_client(db, current_user)
    if not client:
        return {"mode": "INVESTOR_PORTAL", "client_id": None}
    portfolios = db.scalars(select(Portfolio).where(Portfolio.client_id == client.id)).all()
    total_aum = Decimal("0.0000")
    total_pnl = Decimal("0.0000")
    for p in portfolios:
        snap = db.scalar(
            select(ValuationSnapshot)
            .where(ValuationSnapshot.portfolio_id == p.id)
            .order_by(ValuationSnapshot.valued_at.desc())
        )
        if snap:
            total_aum += snap.total_aum_inr
            total_pnl += snap.unrealized_pnl_inr
        else:
            total_aum += p.initial_investment_inr

    portfolio_ids = [p.id for p in portfolios]
    pending_proposals = (
        db.scalars(
            select(ProposalVersion)
            .join(ProposalVersion.proposal)
            .where(
                ProposalVersion.status == "SUBMITTED",
                Proposal.portfolio_id.in_(portfolio_ids),
            )
        ).all()
        if portfolio_ids
        else []
    )

    return {
        "mode": "INVESTOR_PORTAL",
        "synthetic_disclaimer": "SYNTHETIC DEMO DATA — NOT INVESTMENT ADVICE.",
        "client_id": client.id,
        "client_code": client.client_code,
        "onboarding_status": client.onboarding_status,
        "portfolios_count": len(portfolios),
        "total_aum_inr": str(total_aum),
        "unrealized_pnl_inr": str(total_pnl),
        "pending_approvals_count": len(pending_proposals),
    }


# --- Fees ---
@router.get("/fees/schedules", response_model=list[FeeScheduleOut])
def list_fee_schedules(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FeeScheduleOut]:
    rows = db.scalars(select(FeeSchedule).order_by(FeeSchedule.code)).all()
    return [FeeScheduleOut.model_validate(r) for r in rows]


@router.post("/fees/schedules", response_model=FeeScheduleOut, status_code=201)
def create_fee_schedule(
    payload: CreateFeeScheduleRequest,
    staff: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> FeeScheduleOut:
    sched = fee_service.create_fee_schedule(
        db,
        code=payload.code,
        name=payload.name,
        fixed_annual_rate_pct=payload.fixed_annual_rate_pct,
        performance_fee_pct=payload.performance_fee_pct,
        upfront_fee_pct=payload.upfront_fee_pct,
        exit_load_pct=payload.exit_load_pct,
        notes=payload.notes,
        actor_user_id=staff.id,
        actor_role="ADMIN",
        correlation_id=correlation_id,
    )
    return FeeScheduleOut.model_validate(sched)


@router.post("/fees/preview-calculate", response_model=FeeCalculationOut)
def preview_calculate_fee(
    payload: FeePreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> FeeCalculationOut:
    assert_portfolio_access(db, current_user, payload.portfolio_id)
    if payload.post_to_ledger and not is_staff(current_user):
        raise AppError(
            "FORBIDDEN", "Only operations/admin staff can post fee entries to the ledger.", 403
        )
    calc = fee_service.calculate_and_optionally_post_fee(
        db,
        portfolio_id=payload.portfolio_id,
        fee_schedule_id=payload.fee_schedule_id,
        period_days=payload.period_days,
        post_to_ledger=payload.post_to_ledger,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        correlation_id=correlation_id,
    )
    return FeeCalculationOut.model_validate(calc)


@router.get("/fees/calculations", response_model=list[FeeCalculationOut])
def list_fee_calculations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FeeCalculationOut]:
    stmt = select(FeeCalculation).order_by(FeeCalculation.calculated_at.desc())
    if not is_staff(current_user):
        client = get_user_client(db, current_user)
        if not client:
            return []
        stmt = stmt.where(FeeCalculation.client_id == client.id)
    rows = db.scalars(stmt).all()
    return [FeeCalculationOut.model_validate(r) for r in rows]


@router.get("/fees/ledger", response_model=list[FeeLedgerEntryOut])
def list_fee_ledger(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FeeLedgerEntryOut]:
    stmt = select(FeeLedgerEntry).order_by(FeeLedgerEntry.posted_at.desc())
    if not is_staff(current_user):
        client = get_user_client(db, current_user)
        if not client:
            return []
        stmt = stmt.where(FeeLedgerEntry.client_id == client.id)
    rows = db.scalars(stmt).all()
    return [FeeLedgerEntryOut.model_validate(r) for r in rows]


# --- Compliance ---
@router.get("/compliance/rules", response_model=list[ComplianceRuleOut])
def list_compliance_rules(
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "PORTFOLIO_MANAGER", "OPERATIONS")),
    db: Session = Depends(get_db),
) -> list[ComplianceRuleOut]:
    rows = db.scalars(select(ComplianceRule).order_by(ComplianceRule.code)).all()
    return [ComplianceRuleOut.model_validate(r) for r in rows]


@router.patch("/compliance/rules/{code}", response_model=ComplianceRuleOut)
def update_compliance_rule(
    code: str,
    payload: UpdateComplianceRuleRequest,
    staff: User = Depends(require_roles("ADMIN", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ComplianceRuleOut:
    rule = db.get(ComplianceRule, code)
    if not rule:
        raise AppError("RULE_NOT_FOUND", "Compliance rule not found.", 404)
    prev = f"{rule.threshold_value} (enabled={rule.is_enabled})"
    rule.threshold_value = payload.threshold_value
    rule.is_enabled = payload.is_enabled
    rule.updated_at = utc_now()
    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="COMPLIANCE_RULE_UPDATED",
        entity_type="ComplianceRule",
        entity_id=code,
        previous_state=prev,
        new_state=f"{rule.threshold_value} (enabled={rule.is_enabled})",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(rule)
    return ComplianceRuleOut.model_validate(rule)


@router.get("/compliance/alerts", response_model=list[ComplianceAlertOut])
def list_compliance_alerts(
    status: str = Query(default=""),
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
) -> list[ComplianceAlertOut]:
    stmt = select(ComplianceAlert).order_by(ComplianceAlert.created_at.desc())
    if status:
        stmt = stmt.where(ComplianceAlert.status == status)
    rows = db.scalars(stmt).all()
    return [ComplianceAlertOut.model_validate(r) for r in rows]


@router.patch("/compliance/alerts/{alert_id}", response_model=ComplianceAlertOut)
def update_compliance_alert(
    alert_id: str,
    payload: UpdateComplianceAlertRequest,
    staff: User = Depends(require_roles("ADMIN", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ComplianceAlertOut:
    alert = db.get(ComplianceAlert, alert_id)
    if not alert:
        raise AppError("ALERT_NOT_FOUND", "Compliance alert not found.", 404)
    prev = alert.status
    alert.status = payload.status
    alert.resolution_notes = payload.resolution_notes
    alert.resolved_by_user_id = staff.id
    if payload.status == "RESOLVED":
        alert.resolved_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="COMPLIANCE_ALERT_UPDATED",
        entity_type="ComplianceAlert",
        entity_id=alert.id,
        previous_state=prev,
        new_state=payload.status,
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(alert)
    return ComplianceAlertOut.model_validate(alert)


# --- Grievances (21-day SLA per Reg 16(14)) ---
@router.get("/grievances", response_model=list[GrievanceOut])
def list_grievances(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GrievanceOut]:
    stmt = select(Grievance).order_by(Grievance.created_at.desc())
    if not is_staff(current_user):
        client = get_user_client(db, current_user)
        if not client:
            return []
        stmt = stmt.where(Grievance.client_id == client.id)
    rows = db.scalars(stmt).all()
    out = []
    for g in rows:
        _ = g.events
        out.append(GrievanceOut.model_validate(g))
    return out


@router.post("/grievances", response_model=GrievanceOut, status_code=201)
def create_grievance(
    payload: CreateGrievanceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> GrievanceOut:
    if is_staff(current_user):
        if not payload.client_id:
            raise AppError("CLIENT_ID_REQUIRED", "Staff must specify client_id.", 422)
        client = db.get(Client, payload.client_id)
        if not client:
            raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
    else:
        client = get_user_client(db, current_user)
        if not client:
            raise AppError("CLIENT_NOT_FOUND", "No client profile linked to investor.", 404)

    now = utc_now()
    count = len(db.scalars(select(Grievance)).all())
    grv = Grievance(
        grievance_code=f"GRV-2026-{count + 1:04d}",
        client_id=client.id,
        category=payload.category,
        subject=payload.subject,
        description=payload.description,
        status="OPEN",
        sla_due_at=now + timedelta(days=21),
        created_by_user_id=current_user.id,
        created_at=now,
    )
    db.add(grv)
    db.flush()
    db.add(
        GrievanceEvent(
            grievance_id=grv.id,
            actor_user_id=current_user.id,
            status_after="OPEN",
            note="Grievance registered (21-calendar-day SLA applied per Reg 16(14)).",
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        action="GRIEVANCE_CREATED",
        entity_type="Grievance",
        entity_id=grv.id,
        new_state={"grievance_code": grv.grievance_code, "sla_due_at": str(grv.sla_due_at)},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(grv)
    _ = grv.events
    return GrievanceOut.model_validate(grv)


@router.post("/grievances/{grievance_id}/events", response_model=GrievanceOut)
def add_grievance_event(
    grievance_id: str,
    payload: AddGrievanceEventRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> GrievanceOut:
    grv = db.get(Grievance, grievance_id)
    if not grv:
        raise AppError("GRIEVANCE_NOT_FOUND", "Grievance not found.", 404)
    assert_client_access(db, current_user, grv.client_id)
    if not is_staff(current_user) and payload.status_after in {"RESOLVED", "CLOSED"}:
        raise AppError(
            "FORBIDDEN", "Only compliance/admin staff can close/resolve grievances.", 403
        )

    prev = grv.status
    grv.status = payload.status_after
    if payload.status_after == "CLOSED":
        grv.closed_at = utc_now()
    db.add(
        GrievanceEvent(
            grievance_id=grv.id,
            actor_user_id=current_user.id,
            status_after=payload.status_after,
            note=payload.note,
        )
    )
    record_audit_event(
        db,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        action="GRIEVANCE_UPDATED",
        entity_type="Grievance",
        entity_id=grv.id,
        previous_state=prev,
        new_state=payload.status_after,
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(grv)
    _ = grv.events
    return GrievanceOut.model_validate(grv)


# --- Statements ---
@router.get("/statements", response_model=list[StatementReportOut])
def list_statements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[StatementReportOut]:
    stmt = select(StatementReport).order_by(StatementReport.generated_at.desc())
    if not is_staff(current_user):
        client = get_user_client(db, current_user)
        if not client:
            return []
        stmt = stmt.where(StatementReport.client_id == client.id)
    rows = db.scalars(stmt).all()
    return [StatementReportOut.model_validate(r) for r in rows]


@router.post("/statements/generate", response_model=StatementReportOut, status_code=201)
def generate_statement(
    payload: GenerateStatementRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> StatementReportOut:
    assert_portfolio_access(db, current_user, payload.portfolio_id)
    report = statement_service.generate_portfolio_statement(
        db,
        portfolio_id=payload.portfolio_id,
        period_label=payload.period_label,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        correlation_id=correlation_id,
    )
    return StatementReportOut.model_validate(report)


@router.get("/statements/{statement_id}/download")
def download_statement(
    statement_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlainTextResponse:
    report = db.get(StatementReport, statement_id)
    if not report:
        raise AppError("STATEMENT_NOT_FOUND", "Statement report not found.", 404)
    assert_client_access(db, current_user, report.client_id)
    data = json.loads(report.summary_json)
    lines = [
        "================================================================",
        f"ND-PMS / PRIM DEMO PORTFOLIO STATEMENT ({report.report_code})",
        data.get("disclaimer", ""),
        "================================================================",
        f"Client:    {data.get('client_name')} ({data.get('client_code')})",
        f"Portfolio: {data.get('portfolio_name')} ({data.get('portfolio_code')})",
        f"Period:    {data.get('period_label')}",
        f"Generated: {report.generated_at.isoformat()}",
        "",
        f"Holdings Value (INR):   {data.get('holdings_value_inr')}",
        f"Cash Balance (INR):     {data.get('cash_balance_inr')}",
        f"Total AUM (INR):        {data.get('total_aum_inr')}",
        f"Invested Cost (INR):    {data.get('invested_cost_inr')}",
        f"Unrealized P&L (INR):   {data.get('unrealized_pnl_inr')}",
        f"Accrued Fees (INR):     {data.get('total_accrued_fees_inr')}",
        "",
        "HOLDINGS:",
    ]
    for h in data.get("holdings", []):
        lines.append(
            f" - {h['instrument_code']} | {h['units']} units @ ₹{h['current_price_inr']} = ₹{h['current_value_inr']} (P&L ₹{h['unrealized_pnl_inr']})"
        )
    if not data.get("holdings"):
        lines.append(" - No settled holdings in this period.")
    lines.append("")
    lines.append("RECENT ORDERS:")
    for o in data.get("recent_orders", []):
        lines.append(
            f" - {o['order_code']} | {o['action']} | {o['status']} | Units: {o['filled_units']} | Amount: ₹{o['filled_amount_inr']} | Ref: {o['external_ref']}"
        )
    return PlainTextResponse(
        content="\n".join(lines),
        headers={"Content-Disposition": f'attachment; filename="{report.report_code}.txt"'},
    )


# --- Audit Trail (Append-Only; Read-Only API) ---
@router.get("/audit-events", response_model=PaginatedResponse[AuditEventOut])
def list_audit_events(
    entity_type: str = Query(default=""),
    action: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS")),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventOut]:
    stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc())
    if entity_type:
        stmt = stmt.where(AuditEvent.entity_type == entity_type)
    if action:
        stmt = stmt.where(AuditEvent.action.ilike(f"%{action}%"))
    rows = db.scalars(stmt).all()
    total = len(rows)
    paged = rows[(page - 1) * page_size : page * page_size]
    return PaginatedResponse(
        items=[AuditEventOut.model_validate(r) for r in paged],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = db.scalars(
        select(NotificationEvent)
        .where(NotificationEvent.recipient_user_id == current_user.id)
        .order_by(NotificationEvent.created_at.desc())
        .limit(20)
    ).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "body": n.body,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.get("/compliance/portfolio-alerts", response_model=list[PortfolioAlertOut])
def list_all_portfolio_alerts(
    status: str = Query(default=""),
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
) -> list[PortfolioAlertOut]:
    stmt = select(PortfolioAlert).order_by(PortfolioAlert.created_at.desc())
    if status:
        stmt = stmt.where(PortfolioAlert.status == status)
    rows = db.scalars(stmt).all()
    out: list[PortfolioAlertOut] = []
    for a in rows:
        p = db.get(Portfolio, a.portfolio_id)
        c = db.get(Client, a.client_id)
        out.append(
            PortfolioAlertOut(
                id=a.id,
                portfolio_id=a.portfolio_id,
                portfolio_code=p.portfolio_code if p else "",
                client_id=a.client_id,
                client_name=c.full_name if c else "",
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
        )
    return out


@router.get("/compliance/portfolio-reviews", response_model=list[PortfolioReviewOut])
def list_all_portfolio_reviews(
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
) -> list[PortfolioReviewOut]:
    rows = db.scalars(
        select(PortfolioReviewLog).order_by(PortfolioReviewLog.created_at.desc()).limit(50)
    ).all()
    return [PortfolioReviewOut.model_validate(r) for r in rows]
