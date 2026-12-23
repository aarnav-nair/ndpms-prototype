from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, utc_now
from app.core.security import new_uuid

if TYPE_CHECKING:
    from app.models.portfolio import Portfolio


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    client_type: Mapped[str] = mapped_column(String(30), nullable=False, default="INDIVIDUAL")
    synthetic_pan: Mapped[str] = mapped_column(String(20), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, default="Mumbai (Demo)")
    onboarding_status: Mapped[str] = mapped_column(String(30), nullable=False, default="INVITED")
    is_accredited_investor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    user = relationship("User", lazy="selectin")
    contacts: Mapped[list["ClientContact"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    kyc_cases: Mapped[list["KycCase"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    risk_profiles: Mapped[list["RiskProfile"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    mandates: Mapped[list["InvestmentMandate"]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    portfolios: Mapped[list["Portfolio"]] = relationship("Portfolio", back_populates="client")


class ClientContact(Base):
    __tablename__ = "client_contacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    contact_type: Mapped[str] = mapped_column(String(30), nullable=False, default="PRIMARY")
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone_masked: Mapped[str] = mapped_column(String(30), nullable=False)
    address_line: Mapped[str] = mapped_column(String(255), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    client: Mapped["Client"] = relationship(back_populates="contacts")


class KycCase(Base):
    __tablename__ = "kyc_cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="NOT_STARTED")
    pan_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    kra_checked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    aml_screened: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bank_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    demat_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reviewer_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewed_by_user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    client: Mapped["Client"] = relationship(back_populates="kyc_cases")
    documents: Mapped[list["KycDocument"]] = relationship(
        back_populates="kyc_case", cascade="all, delete-orphan"
    )


class KycDocument(Base):
    __tablename__ = "kyc_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    kyc_case_id: Mapped[str] = mapped_column(
        ForeignKey("kyc_cases.id", ondelete="CASCADE"), nullable=False
    )
    doc_type: Mapped[str] = mapped_column(String(50), nullable=False)
    synthetic_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="SUBMITTED")
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    kyc_case: Mapped["KycCase"] = relationship(back_populates="documents")


class RiskProfile(Base):
    __tablename__ = "risk_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(40), nullable=False)
    horizon_years: Mapped[int] = mapped_column(Integer, nullable=False)
    investment_objective: Mapped[str] = mapped_column(String(255), nullable=False)
    liquidity_need: Mapped[str] = mapped_column(String(50), nullable=False, default="MODERATE")
    goals_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    monthly_income_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    monthly_expense_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    existing_assets_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    liabilities_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    emergency_fund_months: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    loss_tolerance_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("10.0000")
    )
    experience_years: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    risk_capacity_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    risk_appetite_score: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    expected_return_range: Mapped[str] = mapped_column(
        String(80), nullable=False, default="5%-7% p.a. (Scenario estimate, not guaranteed)"
    )
    max_equity_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("60.0000")
    )
    max_tactical_etf_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("10.0000")
    )
    guardrail_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    questionnaire_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    assessed_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    client: Mapped["Client"] = relationship(back_populates="risk_profiles")


class Agreement(Base):
    __tablename__ = "agreements"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)

    versions: Mapped[list["AgreementVersion"]] = relationship(
        back_populates="agreement", cascade="all, delete-orphan"
    )


class AgreementVersion(Base):
    __tablename__ = "agreement_versions"
    __table_args__ = (UniqueConstraint("agreement_id", "version_no", name="uq_agreement_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    agreement_id: Mapped[str] = mapped_column(
        ForeignKey("agreements.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    agreement: Mapped["Agreement"] = relationship(back_populates="versions")


class AgreementAcceptance(Base):
    __tablename__ = "agreement_acceptances"
    __table_args__ = (
        UniqueConstraint(
            "client_id", "agreement_version_id", name="uq_client_agreement_acceptance"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    agreement_version_id: Mapped[str] = mapped_column(
        ForeignKey("agreement_versions.id"), nullable=False
    )
    accepted_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    consent_text: Mapped[str] = mapped_column(Text, nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    agreement_version: Mapped["AgreementVersion"] = relationship(lazy="selectin")


class InvestmentMandate(Base):
    __tablename__ = "investment_mandates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    mandate_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    client: Mapped["Client"] = relationship(back_populates="mandates")
    versions: Mapped[list["MandateVersion"]] = relationship(
        back_populates="mandate", cascade="all, delete-orphan", order_by="MandateVersion.version_no"
    )


class MandateVersion(Base):
    __tablename__ = "mandate_versions"
    __table_args__ = (UniqueConstraint("mandate_id", "version_no", name="uq_mandate_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    mandate_id: Mapped[str] = mapped_column(
        ForeignKey("investment_mandates.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_mode: Mapped[str] = mapped_column(String(30), nullable=False, default="PER_ORDER")
    min_investment_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    max_single_instrument_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    max_associate_amc_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    allowed_channels: Mapped[str] = mapped_column(
        String(120), nullable=False, default="MUTUAL_FUND_RTA_SIMULATOR,ETF_EXCHANGE_SIMULATOR"
    )
    allow_sif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    accepted_by_investor_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    mandate: Mapped["InvestmentMandate"] = relationship(back_populates="versions")
