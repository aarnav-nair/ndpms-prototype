from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.auth import DemoEmail
from app.schemas.common import ORMModel


class CreateClientRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: DemoEmail
    phone_masked: str = Field(default="+91-98XXX-00000", max_length=30)
    city: str = Field(default="Mumbai (Demo)", max_length=100)
    address_line: str = Field(default="Synthetic Demo Residency, Mumbai", max_length=255)
    synthetic_pan: str = Field(default="DEMOP1234A", min_length=10, max_length=20)
    client_type: str = Field(default="INDIVIDUAL")
    is_accredited_investor: bool = False
    create_investor_login: bool = True
    investor_password: str = Field(default="DemoUser@2026!", min_length=8, max_length=128)


class KycDocumentOut(ORMModel):
    id: str
    doc_type: str
    synthetic_ref: str
    status: str
    uploaded_at: datetime


class KycCaseOut(ORMModel):
    id: str
    client_id: str
    status: str
    pan_verified: bool
    kra_checked: bool
    aml_screened: bool
    bank_verified: bool
    demat_verified: bool
    reviewer_notes: str
    reviewed_at: datetime | None
    created_at: datetime
    documents: list[KycDocumentOut] = []


class KycSubmitRequest(BaseModel):
    pan_doc_ref: str = Field(default="SYNTH-PAN-CARD-01", max_length=100)
    ovd_doc_ref: str = Field(default="SYNTH-OVD-PROOF-01", max_length=100)
    bank_proof_ref: str = Field(default="SYNTH-CANCELLED-CHQ-01", max_length=100)
    demat_cml_ref: str = Field(default="SYNTH-DP-CML-01", max_length=100)


class KycReviewRequest(BaseModel):
    decision: str = Field(pattern="^(VERIFIED|REJECTED)$")
    pan_verified: bool = True
    kra_checked: bool = True
    aml_screened: bool = True
    bank_verified: bool = True
    demat_verified: bool = True
    reviewer_notes: str = Field(default="", max_length=1000)


class RiskProfileRequest(BaseModel):
    score: int = Field(ge=1, le=100)
    risk_category: str = Field(pattern="^(CONSERVATIVE|MODERATELY_CONSERVATIVE|MODERATE|GROWTH)$")
    horizon_years: int = Field(ge=1, le=50)
    investment_objective: str = Field(min_length=5, max_length=255)
    liquidity_need: str = Field(default="MODERATE", max_length=50)


class RiskProfileOut(ORMModel):
    id: str
    client_id: str
    score: int
    risk_category: str
    horizon_years: int
    investment_objective: str
    liquidity_need: str
    goals_json: str = "[]"
    monthly_income_inr: Decimal = Decimal("0.0000")
    monthly_expense_inr: Decimal = Decimal("0.0000")
    existing_assets_inr: Decimal = Decimal("0.0000")
    liabilities_inr: Decimal = Decimal("0.0000")
    emergency_fund_months: int = 6
    loss_tolerance_pct: Decimal = Decimal("10.0000")
    experience_years: int = 2
    risk_capacity_score: int = 50
    risk_appetite_score: int = 50
    expected_return_range: str = "5-7% p.a. (illustrative scenario)"
    max_equity_pct: Decimal = Decimal("60.0000")
    max_tactical_etf_pct: Decimal = Decimal("10.0000")
    guardrail_notes: str = ""
    questionnaire_json: str = "{}"
    assessed_at: datetime


class AgreementVersionOut(ORMModel):
    id: str
    agreement_id: str
    code: str = ""
    title: str = ""
    category: str = ""
    version_no: int
    content_markdown: str
    content_hash: str
    effective_from: datetime
    accepted: bool = False
    accepted_at: datetime | None = None


class AcceptAgreementRequest(BaseModel):
    agreement_version_id: str
    consent_text: str = Field(min_length=10, max_length=500)


class CreateMandateRequest(BaseModel):
    min_investment_inr: Decimal = Field(default=Decimal("2500000.0000"), ge=0)
    max_single_instrument_pct: Decimal = Field(default=Decimal("40.0000"), gt=0, le=100)
    max_associate_amc_pct: Decimal = Field(default=Decimal("25.0000"), ge=0, le=100)
    allowed_channels: str = Field(default="MUTUAL_FUND_RTA_SIMULATOR,ETF_EXCHANGE_SIMULATOR")
    approval_mode: str = Field(default="PER_ORDER", pattern="^PER_ORDER$")


class MandateVersionOut(ORMModel):
    id: str
    mandate_id: str
    version_no: int
    approval_mode: str
    min_investment_inr: Decimal
    max_single_instrument_pct: Decimal
    max_associate_amc_pct: Decimal
    allowed_channels: str
    allow_sif: bool
    status: str
    accepted_by_investor_at: datetime | None
    created_at: datetime


class ClientOut(ORMModel):
    id: str
    client_code: str
    user_id: str | None
    full_name: str
    client_type: str
    synthetic_pan: str
    city: str
    onboarding_status: str
    is_accredited_investor: bool
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class ClientDetailOut(ClientOut):
    email: str | None = None
    phone_masked: str | None = None
    address_line: str | None = None
    latest_kyc: KycCaseOut | None = None
    latest_risk_profile: RiskProfileOut | None = None
    active_mandate: MandateVersionOut | None = None
    agreements_accepted_count: int = 0
    agreements_required_count: int = 3


class CashDepositRequest(BaseModel):
    portfolio_id: str
    amount_inr: Decimal = Field(gt=0, le=Decimal("1000000000"))
    description: str = Field(default="Synthetic demo client bank transfer", max_length=255)
