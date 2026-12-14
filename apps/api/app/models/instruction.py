from datetime import datetime
from decimal import Decimal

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


class Proposal(Base):
    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    current_version_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    portfolio = relationship("Portfolio", lazy="selectin")
    versions: Mapped[list["ProposalVersion"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        order_by="ProposalVersion.version_no",
    )


class ProposalVersion(Base):
    __tablename__ = "proposal_versions"
    __table_args__ = (UniqueConstraint("proposal_id", "version_no", name="uq_proposal_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_id: Mapped[str] = mapped_column(
        ForeignKey("proposals.id", ondelete="CASCADE"), nullable=False
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    mandate_version_id: Mapped[str] = mapped_column(
        ForeignKey("mandate_versions.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="DRAFT")
    is_rebalance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    risk_disclosure_snapshot: Mapped[str] = mapped_column(Text, nullable=False)
    fee_impact_snapshot: Mapped[str] = mapped_column(Text, nullable=False, default="")
    total_proposed_amount_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    proposed_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    proposal: Mapped["Proposal"] = relationship(back_populates="versions")
    lines: Mapped[list["ProposalLine"]] = relationship(
        back_populates="proposal_version", cascade="all, delete-orphan", lazy="selectin"
    )
    instructions: Mapped[list["ClientInstruction"]] = relationship(
        back_populates="proposal_version", cascade="all, delete-orphan", lazy="selectin"
    )


class ProposalLine(Base):
    __tablename__ = "proposal_lines"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    proposal_version_id: Mapped[str] = mapped_column(
        ForeignKey("proposal_versions.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(10), nullable=False)
    target_allocation_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    estimated_units: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    assumed_price_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    price_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    execution_channel: Mapped[str] = mapped_column(String(50), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")

    proposal_version: Mapped["ProposalVersion"] = relationship(back_populates="lines")
    instrument = relationship("Instrument", lazy="selectin")


class ClientInstruction(Base):
    __tablename__ = "client_instructions"
    __table_args__ = (
        UniqueConstraint(
            "proposal_version_id", "investor_user_id", name="uq_instruction_per_version"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    client_id: Mapped[str] = mapped_column(ForeignKey("clients.id"), nullable=False)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id"), nullable=False)
    proposal_version_id: Mapped[str] = mapped_column(
        ForeignKey("proposal_versions.id"), nullable=False
    )
    mandate_version_id: Mapped[str] = mapped_column(
        ForeignKey("mandate_versions.id"), nullable=False
    )
    investor_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    confirmation_text: Mapped[str] = mapped_column(Text, nullable=False)
    confirmation_version: Mapped[str] = mapped_column(
        String(30), nullable=False, default="ND-CONSENT-DEMO-V1"
    )
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rejection_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    proposal_version: Mapped["ProposalVersion"] = relationship(back_populates="instructions")
    orders = relationship("Order", back_populates="client_instruction")
