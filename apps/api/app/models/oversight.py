from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, utc_now
from app.core.security import new_uuid

if TYPE_CHECKING:
    from app.models.portfolio import Portfolio


class FeeSchedule(Base):
    __tablename__ = "fee_schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    fixed_annual_rate_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    performance_fee_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    upfront_fee_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    exit_load_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class FeeCalculation(Base):
    __tablename__ = "fee_calculations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"), nullable=False)
    fee_schedule_id: Mapped[str] = mapped_column(ForeignKey("fee_schedules.id"), nullable=False)
    aum_basis_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    rate_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    period_days: Mapped[int] = mapped_column(Integer, nullable=False)
    formula_text: Mapped[str] = mapped_column(String(255), nullable=False)
    fee_amount_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class FeeLedgerEntry(Base):
    __tablename__ = "fee_ledger_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"), nullable=False)
    fee_calculation_id: Mapped[str] = mapped_column(
        ForeignKey("fee_calculations.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACCRUED")
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    posted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class StatementReport(Base):
    __tablename__ = "statement_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"), nullable=False)
    period_label: Mapped[str] = mapped_column(String(60), nullable=False)
    summary_json: Mapped[str] = mapped_column(Text, nullable=False)
    generated_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ComplianceRule(Base):
    __tablename__ = "compliance_rules"

    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    threshold_value: Mapped[str] = mapped_column(String(80), nullable=False)
    source_citation: Mapped[str] = mapped_column(String(200), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ComplianceAlert(Base):
    __tablename__ = "compliance_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    rule_code: Mapped[str] = mapped_column(ForeignKey("compliance_rules.code"), nullable=False)
    client_id: Mapped[str | None] = mapped_column(ForeignKey("clients.id"), nullable=True)
    portfolio_id: Mapped[str | None] = mapped_column(ForeignKey("portfolios.id"), nullable=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="WARNING")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resolved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Grievance(Base):
    __tablename__ = "grievances"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    grievance_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="OPEN")
    sla_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["GrievanceEvent"]] = relationship(
        back_populates="grievance",
        cascade="all, delete-orphan",
        order_by="GrievanceEvent.created_at",
    )


class GrievanceEvent(Base):
    __tablename__ = "grievance_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    grievance_id: Mapped[str] = mapped_column(
        ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    status_after: Mapped[str] = mapped_column(String(30), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    grievance: Mapped["Grievance"] = relationship(back_populates="events")


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(50), nullable=False, default="SYSTEM")
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity_id: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    previous_state: Mapped[str] = mapped_column(Text, nullable=False, default="")
    new_state: Mapped[str] = mapped_column(Text, nullable=False, default="")
    correlation_id: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )


class NotificationEvent(Base):
    __tablename__ = "notification_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    recipient_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class PortfolioAlert(Base):
    __tablename__ = "portfolio_alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="WARNING")
    metric_value: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    threshold_value: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    resolved_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    portfolio: Mapped["Portfolio"] = relationship("Portfolio", back_populates="alerts")


class PortfolioReviewLog(Base):
    __tablename__ = "portfolio_reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    review_cadence: Mapped[str] = mapped_column(
        String(30), nullable=False, default="MONTHLY_INTERNAL"
    )
    period_label: Mapped[str] = mapped_column(String(60), nullable=False)
    portfolio_return_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    drawdown_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    summary_notes: Mapped[str] = mapped_column(Text, nullable=False)
    reviewer_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    portfolio: Mapped["Portfolio"] = relationship("Portfolio", back_populates="reviews")


class MomentumSignal(Base):
    __tablename__ = "momentum_signals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    portfolio_id: Mapped[str | None] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=True, index=True
    )
    as_of_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    signal: Mapped[str] = mapped_column(String(30), nullable=False)
    price_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    sma_50: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    sma_200: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    macd_line: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    macd_signal: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    macd_hist: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    rsi_14: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    adx_14: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    plus_di_14: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    minus_di_14: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    return_3m_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    return_6m_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    return_12m_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    breakdown_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False, index=True
    )
