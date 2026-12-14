from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ProposalLineInput(BaseModel):
    instrument_id: str
    action: str = Field(pattern="^(BUY|SELL)$")
    target_allocation_pct: Decimal = Field(ge=0, le=100)
    amount_inr: Decimal = Field(gt=0)


class CreateProposalRequest(BaseModel):
    portfolio_id: str
    title: str = Field(min_length=3, max_length=200)
    is_rebalance: bool = False
    rationale: str = Field(min_length=10, max_length=2000)
    risk_disclosure_snapshot: str = Field(
        default=(
            "DEMO DISCLOSURE: Mutual fund and ETF investments are subject to market risks. "
            "Synthetic NAV/prices are for local workflow demonstration only and do not represent "
            "investment advice, guaranteed returns, or SEBI-approved portfolio management."
        ),
        min_length=10,
        max_length=3000,
    )
    lines: list[ProposalLineInput] = Field(min_length=1)


class ReviseProposalRequest(BaseModel):
    rationale: str = Field(min_length=10, max_length=2000)
    risk_disclosure_snapshot: str = Field(min_length=10, max_length=3000)
    is_rebalance: bool = False
    lines: list[ProposalLineInput] = Field(min_length=1)


class ProposalLineOut(ORMModel):
    id: str
    instrument_id: str
    instrument_code: str = ""
    instrument_name: str = ""
    action: str
    target_allocation_pct: Decimal
    amount_inr: Decimal
    estimated_units: Decimal
    assumed_price_inr: Decimal
    price_timestamp: datetime
    execution_channel: str
    currency: str


class ClientInstructionInput(BaseModel):
    proposal_version_id: str
    decision: str = Field(pattern="^(APPROVED|REJECTED)$")
    confirmation_text: str = Field(min_length=10, max_length=1000)
    rejection_reason: str = Field(default="", max_length=1000)


class ClientInstructionOut(ORMModel):
    id: str
    client_id: str
    portfolio_id: str
    proposal_version_id: str
    mandate_version_id: str
    investor_user_id: str
    status: str
    confirmation_text: str
    confirmation_version: str
    snapshot_hash: str
    rejection_reason: str
    expires_at: datetime
    decided_at: datetime
    revoked_at: datetime | None
    has_orders: bool = False


class ProposalVersionOut(ORMModel):
    id: str
    proposal_id: str
    version_no: int
    mandate_version_id: str
    status: str
    is_rebalance: bool
    rationale: str
    risk_disclosure_snapshot: str
    fee_impact_snapshot: str
    total_proposed_amount_inr: Decimal
    snapshot_hash: str
    proposed_by_user_id: str
    submitted_at: datetime | None
    created_at: datetime
    lines: list[ProposalLineOut] = []
    instruction: ClientInstructionOut | None = None


class ProposalOut(ORMModel):
    id: str
    proposal_code: str
    portfolio_id: str
    portfolio_name: str = ""
    client_id: str = ""
    client_name: str = ""
    title: str
    current_version_no: int
    created_at: datetime
    latest_version: ProposalVersionOut | None = None
    versions: list[ProposalVersionOut] = []


class ExecuteOrderRequest(BaseModel):
    outcome: str = Field(
        default="EXECUTED", pattern="^(EXECUTED|PARTIALLY_EXECUTED|FAILED|CANCELLED)$"
    )
    fill_ratio: Decimal = Field(default=Decimal("1.0"), gt=0, le=1)
    notes: str = Field(default="", max_length=500)


class OrderEventOut(ORMModel):
    id: str
    previous_status: str
    new_status: str
    message: str
    actor_user_id: str
    created_at: datetime


class ExecutionOut(ORMModel):
    id: str
    external_ref: str
    execution_channel: str
    status: str
    fill_price_inr: Decimal
    filled_units: Decimal
    fill_amount_inr: Decimal
    notes: str
    executed_at: datetime


class OrderOut(ORMModel):
    id: str
    order_code: str
    client_id: str
    portfolio_id: str
    client_instruction_id: str
    proposal_line_id: str
    instrument_id: str
    instrument_code: str = ""
    instrument_name: str = ""
    action: str
    execution_channel: str
    status: str
    ordered_amount_inr: Decimal
    ordered_units: Decimal
    filled_amount_inr: Decimal
    filled_units: Decimal
    mock_external_ref: str
    created_at: datetime
    updated_at: datetime
    events: list[OrderEventOut] = []
    executions: list[ExecutionOut] = []
