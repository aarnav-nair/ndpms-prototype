from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class EtfDetailUpsertRequest(BaseModel):
    isin: str = Field(min_length=6, max_length=20)
    ticker: str = Field(min_length=2, max_length=30)
    asset_class: str = Field(min_length=2, max_length=40)
    primary_index: str = Field(min_length=2, max_length=120)
    provider: str = Field(min_length=2, max_length=120)
    replication_method: str = Field(default="PHYSICAL_FULL", max_length=40)
    aum_cr: Decimal = Field(ge=0)
    avg_daily_volume_cr: Decimal = Field(ge=0)
    bid_ask_spread_pct: Decimal = Field(ge=0, le=100)
    tracking_error_pct: Decimal = Field(ge=0, le=100)
    tracking_diff_pct: Decimal = Field(default=Decimal("0.0000"))
    inav_inr: Decimal = Field(gt=0)
    top10_concentration_pct: Decimal = Field(default=Decimal("45.0000"), ge=0, le=100)
    sector_weights: dict[str, float] = Field(default_factory=dict)
    counterparty_risk_flag: bool = False
    zero_volume_flag: bool = False
    is_tactical_momentum: bool = False


class EtfEvaluationOut(BaseModel):
    instrument_id: str
    code: str
    name: str
    instrument_type: str
    amc_name: str
    isin: str
    ticker: str
    asset_class: str
    primary_index: str
    provider: str
    replication_method: str
    expense_ratio_pct: Decimal
    aum_cr: Decimal
    avg_daily_volume_cr: Decimal
    bid_ask_spread_pct: Decimal
    tracking_error_pct: Decimal
    tracking_diff_pct: Decimal
    last_price_inr: Decimal
    inav_inr: Decimal
    premium_discount_pct: Decimal
    top10_concentration_pct: Decimal
    sector_weights: dict[str, float]
    counterparty_risk_flag: bool
    zero_volume_flag: bool
    is_tactical_momentum: bool
    cost_score: Decimal
    liquidity_score: Decimal
    composite_rank_score: Decimal
    is_excluded: bool
    selection_status: str
    flags: list[str]
    excluded_reasons: list[str]
    rationale_summary: str
    data_source: str = "SYNTHETIC_DEMO_FEED"
    price_updated_at: datetime | None = None
    evaluated_at: datetime


class RiskQuestionnaireRequest(BaseModel):
    goals: list[str] = Field(min_length=1)
    horizon_years: int = Field(ge=1, le=50)
    liquidity_need: str = Field(pattern="^(LOW|MODERATE|HIGH)$")
    monthly_income_inr: Decimal = Field(ge=0)
    monthly_expense_inr: Decimal = Field(ge=0)
    existing_assets_inr: Decimal = Field(ge=0)
    liabilities_inr: Decimal = Field(ge=0)
    emergency_fund_months: int = Field(ge=0, le=120)
    loss_tolerance_pct: Decimal = Field(ge=0, le=100)
    experience_years: int = Field(ge=0, le=60)
    investment_objective: str = Field(
        default="Risk-controlled wealth accumulation via Direct MF & ETFs",
        min_length=5,
        max_length=255,
    )
    fixed_income_dominant: bool = False


class RiskProfileAssessmentOut(ORMModel):
    id: str
    client_id: str
    score: int
    risk_category: str
    horizon_years: int
    investment_objective: str
    liquidity_need: str
    goals: list[str]
    monthly_income_inr: Decimal
    monthly_expense_inr: Decimal
    existing_assets_inr: Decimal
    liabilities_inr: Decimal
    emergency_fund_months: int
    loss_tolerance_pct: Decimal
    experience_years: int
    risk_capacity_score: int
    risk_appetite_score: int
    expected_return_range: str
    max_equity_pct: Decimal
    max_tactical_etf_pct: Decimal
    guardrail_notes: str
    warnings: list[str]
    assessed_at: datetime


class PortfolioAlertOut(ORMModel):
    id: str
    portfolio_id: str
    portfolio_code: str = ""
    client_id: str
    client_name: str = ""
    alert_type: str
    severity: str
    metric_value: Decimal
    threshold_value: Decimal
    status: str
    message: str
    resolution_notes: str
    resolved_by_user_id: str | None
    created_at: datetime
    resolved_at: datetime | None


class ResolvePortfolioAlertRequest(BaseModel):
    resolution_notes: str = Field(min_length=5, max_length=1000)


class PortfolioReviewCreateRequest(BaseModel):
    review_cadence: str = Field(pattern="^(MONTHLY_INTERNAL|QUARTERLY_CLIENT)$")
    period_label: str = Field(min_length=3, max_length=40)
    summary_notes: str = Field(min_length=5, max_length=2000)


class PortfolioReviewOut(ORMModel):
    id: str
    portfolio_id: str
    client_id: str
    review_cadence: str
    period_label: str
    portfolio_return_pct: Decimal
    drawdown_pct: Decimal
    summary_notes: str
    reviewer_user_id: str
    created_at: datetime


class PortfolioMonitoringSummaryOut(BaseModel):
    portfolio_id: str
    portfolio_code: str
    client_id: str
    client_name: str
    high_water_mark_inr: Decimal
    last_value_inr: Decimal
    current_drawdown_pct: Decimal
    volatility_30d_pct: Decimal
    benchmark_tracking_error_pct: Decimal
    review_threshold_pct: Decimal
    high_risk_threshold_pct: Decimal
    open_alerts_count: int
    last_monitored_at: datetime | None
    alerts: list[PortfolioAlertOut]
    reviews: list[PortfolioReviewOut]


class MomentumScoreComponent(BaseModel):
    indicator: str
    value: str
    points: int
    note: str


class MomentumSignalOut(BaseModel):
    id: str | None = None
    instrument_id: str
    instrument_code: str
    instrument_name: str
    portfolio_id: str | None = None
    as_of_date: datetime | None = None
    score: int
    signal: str
    state_label: str
    price_inr: Decimal | None = None
    sma_50: Decimal | None = None
    sma_200: Decimal | None = None
    macd_line: Decimal | None = None
    macd_signal: Decimal | None = None
    macd_hist: Decimal | None = None
    rsi_14: Decimal | None = None
    adx_14: Decimal | None = None
    plus_di_14: Decimal | None = None
    minus_di_14: Decimal | None = None
    return_3m_pct: Decimal | None = None
    return_6m_pct: Decimal | None = None
    return_12m_pct: Decimal | None = None
    threshold_score: int = 50
    breakdown: list[MomentumScoreComponent]
    rationale: str
    computed_at: datetime


class PortfolioMomentumResponse(BaseModel):
    portfolio_id: str
    portfolio_code: str
    threshold_score: int
    items: list[MomentumSignalOut]
