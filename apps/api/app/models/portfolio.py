from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, utc_now
from app.core.security import new_uuid


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(40), nullable=False)
    product_category: Mapped[str] = mapped_column(String(80), nullable=False)
    amc_name: Mapped[str] = mapped_column(String(120), nullable=False)
    plan_type: Mapped[str] = mapped_column(String(30), nullable=False, default="DIRECT")
    is_direct_plan: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_associate_amc: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_sif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    execution_channel: Mapped[str] = mapped_column(String(50), nullable=False)
    risk_label: Mapped[str] = mapped_column(String(40), nullable=False)
    min_order_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("5000.0000")
    )
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expense_ratio_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.1500")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    prices: Mapped[list["InstrumentPrice"]] = relationship(
        back_populates="instrument",
        cascade="all, delete-orphan",
        order_by="InstrumentPrice.priced_at.desc()",
    )


class InstrumentPrice(Base):
    __tablename__ = "instrument_prices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), nullable=False
    )
    nav_or_price_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    priced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    source_label: Mapped[str] = mapped_column(
        String(60), nullable=False, default="SYNTHETIC_DEMO_FEED"
    )

    instrument: Mapped["Instrument"] = relationship(back_populates="prices")


class Portfolio(Base):
    __tablename__ = "portfolios"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    portfolio_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    mandate_version_id: Mapped[str] = mapped_column(
        ForeignKey("mandate_versions.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    initial_investment_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ACTIVE")
    created_by_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    client = relationship("Client", back_populates="portfolios", lazy="selectin")
    mandate_version = relationship("MandateVersion", lazy="selectin")
    allocations: Mapped[list["PortfolioAllocation"]] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan", lazy="selectin"
    )


class PortfolioAllocation(Base):
    __tablename__ = "portfolio_allocations"
    __table_args__ = (
        UniqueConstraint("portfolio_id", "instrument_id", name="uq_portfolio_allocation_inst"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    portfolio_id: Mapped[str] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.id"), nullable=False)
    target_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="allocations")
    instrument: Mapped["Instrument"] = relationship(lazy="selectin")
