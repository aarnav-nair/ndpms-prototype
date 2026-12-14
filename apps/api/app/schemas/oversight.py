from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class FeeScheduleOut(ORMModel):
    id: str
    code: str
    name: str
    fixed_annual_rate_pct: Decimal
    performance_fee_pct: Decimal
    upfront_fee_pct: Decimal
    exit_load_pct: Decimal
    is_active: bool
    notes: str


class CreateFeeScheduleRequest(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=3, max_length=150)
    fixed_annual_rate_pct: Decimal = Field(ge=0, le=5)
    performance_fee_pct: Decimal = Field(default=Decimal("0.0000"), ge=0, le=50)
    upfront_fee_pct: Decimal = Field(default=Decimal("0.0000"), ge=0)
    exit_load_pct: Decimal = Field(default=Decimal("0.0000"), ge=0)
    notes: str = Field(default="", max_length=500)


class FeePreviewRequest(BaseModel):
    portfolio_id: str
    fee_schedule_id: str
    period_days: int = Field(default=90, ge=1, le=366)
    post_to_ledger: bool = False


class FeeCalculationOut(ORMModel):
    id: str
    client_id: str
    portfolio_id: str
    fee_schedule_id: str
    aum_basis_inr: Decimal
    rate_pct: Decimal
    period_days: int
    formula_text: str
    fee_amount_inr: Decimal
    calculated_at: datetime


class FeeLedgerEntryOut(ORMModel):
    id: str
    client_id: str
    portfolio_id: str
    fee_calculation_id: str
    status: str
    amount_inr: Decimal
    posted_at: datetime


class ComplianceRuleOut(ORMModel):
    code: str
    name: str
    threshold_value: str
    source_citation: str
    is_enabled: bool
    updated_at: datetime


class UpdateComplianceRuleRequest(BaseModel):
    threshold_value: str = Field(min_length=1, max_length=80)
    is_enabled: bool = True


class ComplianceAlertOut(ORMModel):
    id: str
    rule_code: str
    client_id: str | None
    portfolio_id: str | None
    severity: str
    status: str
    message: str
    resolution_notes: str
    created_at: datetime
    resolved_at: datetime | None


class UpdateComplianceAlertRequest(BaseModel):
    status: str = Field(pattern="^(OPEN|ACKNOWLEDGED|RESOLVED)$")
    resolution_notes: str = Field(default="", max_length=1000)


class CreateGrievanceRequest(BaseModel):
    client_id: str | None = None
    category: str = Field(min_length=3, max_length=60)
    subject: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=2000)


class AddGrievanceEventRequest(BaseModel):
    status_after: str = Field(pattern="^(OPEN|IN_PROGRESS|RESOLVED|CLOSED)$")
    note: str = Field(min_length=3, max_length=1000)


class GrievanceEventOut(ORMModel):
    id: str
    actor_user_id: str
    status_after: str
    note: str
    created_at: datetime


class GrievanceOut(ORMModel):
    id: str
    grievance_code: str
    client_id: str
    category: str
    subject: str
    description: str
    status: str
    sla_due_at: datetime
    created_at: datetime
    closed_at: datetime | None
    events: list[GrievanceEventOut] = []


class GenerateStatementRequest(BaseModel):
    portfolio_id: str
    period_label: str = Field(default="Q3 FY2026-27 (Demo)", min_length=3, max_length=60)


class StatementReportOut(ORMModel):
    id: str
    report_code: str
    client_id: str
    portfolio_id: str
    period_label: str
    summary_json: str
    generated_at: datetime


class AuditEventOut(ORMModel):
    id: str
    actor_user_id: str | None
    actor_role: str
    action: str
    entity_type: str
    entity_id: str
    previous_state: str
    new_state: str
    correlation_id: str
    created_at: datetime
