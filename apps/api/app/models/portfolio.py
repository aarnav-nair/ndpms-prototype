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
    from app.models.oversight import PortfolioAlert, PortfolioReviewLog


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
    etf_detail: Mapped["EtfUniverseDetail | None"] = relationship(
        back_populates="instrument", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    etf_scorecard: Mapped["EtfScorecard | None"] = relationship(
        back_populates="instrument", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )


class EtfUniverseDetail(Base):
    __tablename__ = "etf_universe"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    isin: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    ticker: Mapped[str] = mapped_column(String(30), nullable=False)
    asset_class: Mapped[str] = mapped_column(String(50), nullable=False, default="LARGE_CAP_EQUITY")
    primary_index: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(120), nullable=False)
    replication_method: Mapped[str] = mapped_column(String(30), nullable=False, default="FULL")
    aum_cr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    avg_daily_volume_cr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    bid_ask_spread_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    tracking_error_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    tracking_diff_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    inav_inr: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    premium_discount_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    top10_concentration_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("45.0000")
    )
    sector_weights_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    counterparty_risk_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    zero_volume_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_tactical_momentum: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    instrument: Mapped["Instrument"] = relationship(back_populates="etf_detail")


class EtfScorecard(Base):
    __tablename__ = "etf_scorecards"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    instrument_id: Mapped[str] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    cost_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    liquidity_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    composite_rank_score: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    is_excluded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    selection_status: Mapped[str] = mapped_column(String(20), nullable=False, default="ELIGIBLE")
    flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    excluded_reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    rationale_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    instrument: Mapped["Instrument"] = relationship(back_populates="etf_scorecard")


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
    high_water_mark_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    last_value_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 4), nullable=False, default=Decimal("0.0000")
    )
    current_drawdown_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    volatility_30d_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    benchmark_tracking_error_pct: Mapped[Decimal] = mapped_column(
        Numeric(8, 4), nullable=False, default=Decimal("0.0000")
    )
    last_monitored_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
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
    alerts: Mapped[list["PortfolioAlert"]] = relationship(
        "PortfolioAlert", back_populates="portfolio", cascade="all, delete-orphan"
    )
    reviews: Mapped[list["PortfolioReviewLog"]] = relationship(
        "PortfolioReviewLog", back_populates="portfolio", cascade="all, delete-orphan"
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
