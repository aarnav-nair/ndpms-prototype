from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class CreateInstrumentRequest(BaseModel):
    code: str = Field(min_length=4, max_length=40, pattern="^DEMO-[A-Z0-9-]+$")
    name: str = Field(min_length=3, max_length=200)
    instrument_type: str = Field(pattern="^(MF_DIRECT|INDEX_FUND_DIRECT|ETF|SIF)$")
    product_category: str = Field(min_length=2, max_length=80)
    amc_name: str = Field(min_length=2, max_length=120)
    is_direct_plan: bool = True
    is_associate_amc: bool = False
    is_sif: bool = False
    execution_channel: str = Field(pattern="^(MUTUAL_FUND_RTA_SIMULATOR|ETF_EXCHANGE_SIMULATOR)$")
    risk_label: str = Field(default="MODERATE", max_length=40)
    min_order_inr: Decimal = Field(default=Decimal("5000.0000"), gt=0)
    lot_size: int = Field(default=1, ge=1)
    expense_ratio_pct: Decimal = Field(default=Decimal("0.1500"), ge=0, le=5)
    initial_price_inr: Decimal = Field(gt=0)


class UpdateInstrumentPriceRequest(BaseModel):
    nav_or_price_inr: Decimal = Field(gt=0)
    source_label: str = Field(default="SYNTHETIC_DEMO_MANUAL", max_length=60)


class InstrumentOut(ORMModel):
    id: str
    code: str
    name: str
    instrument_type: str
    product_category: str
    amc_name: str
    plan_type: str
    is_direct_plan: bool
    is_associate_amc: bool
    is_sif: bool
    execution_channel: str
    risk_label: str
    min_order_inr: Decimal
    lot_size: int
    expense_ratio_pct: Decimal
    is_active: bool
    is_synthetic: bool
    latest_price_inr: Decimal | None = None
    latest_priced_at: datetime | None = None
    etf_selection_status: str | None = None
    etf_is_excluded: bool | None = None
    etf_rationale: str | None = None


class AllocationItem(BaseModel):
    instrument_id: str
    target_pct: Decimal = Field(gt=0, le=100)


class CreatePortfolioRequest(BaseModel):
    client_id: str
    name: str = Field(min_length=3, max_length=150)
    initial_investment_inr: Decimal = Field(gt=0)
    allocations: list[AllocationItem] = Field(min_length=1)


class UpdateAllocationsRequest(BaseModel):
    allocations: list[AllocationItem] = Field(min_length=1)


class AllocationOut(ORMModel):
    id: str
    instrument_id: str
    instrument_code: str = ""
    instrument_name: str = ""
    execution_channel: str = ""
    target_pct: Decimal


class PortfolioOut(ORMModel):
    id: str
    portfolio_code: str
    client_id: str
    client_name: str = ""
    mandate_version_id: str
    name: str
    currency: str
    initial_investment_inr: Decimal
    high_water_mark_inr: Decimal = Decimal("0.0000")
    last_value_inr: Decimal = Decimal("0.0000")
    current_drawdown_pct: Decimal = Decimal("0.0000")
    volatility_30d_pct: Decimal = Decimal("0.0000")
    benchmark_tracking_error_pct: Decimal = Decimal("0.0000")
    last_monitored_at: datetime | None = None
    status: str
    created_at: datetime
    allocations: list[AllocationOut] = []


class HoldingOut(ORMModel):
    id: str
    portfolio_id: str
    instrument_id: str
    instrument_code: str
    instrument_name: str
    execution_channel: str
    units: Decimal
    avg_cost_inr: Decimal
    invested_cost_inr: Decimal
    current_price_inr: Decimal
    current_value_inr: Decimal
    unrealized_pnl_inr: Decimal
    absolute_return_pct: Decimal
    updated_at: datetime


class CashLedgerEntryOut(ORMModel):
    id: str
    portfolio_id: str
    entry_type: str
    amount_inr: Decimal
    balance_after_inr: Decimal
    reference_type: str
    reference_id: str
    description: str
    created_at: datetime


class ValuationSnapshotOut(ORMModel):
    id: str
    portfolio_id: str
    holdings_value_inr: Decimal
    cash_balance_inr: Decimal
    total_aum_inr: Decimal
    invested_cost_inr: Decimal
    unrealized_pnl_inr: Decimal
    valued_at: datetime
