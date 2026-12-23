# 09 — ETF Due Diligence, Client Risk Profiling, Portfolio Monitoring & Momentum Signal Methodology (Demo Research)

> **Disclaimer:** Synthetic local prototype research notes only. None of the thresholds, scenario return bands, or quantitative momentum rules below constitute investment advice, SEBI-approved methodology, or live trading automation.

## 1. ETF Selection Framework (Fit · Efficiency · Tradability)
- **Fit:** Underlying index, asset class (`EQUITY`, `COMMODITY`, `DEBT`), replication method (`PHYSICAL_FULL`, `PHYSICAL_SAMPLING`, `PHYSICAL_BULLION`), top-10 concentration, and sector weights are stored in `etf_universe`.
- **Efficiency:** Expense ratio (`TER`) and tracking error (`TE`) are combined into `cost_score = 0.5 * TER + 0.5 * TE`. Tracking difference and iNAV premium/discount (`(last_price - iNAV) / iNAV * 100`) are monitored for dislocation.
- **Tradability:** `liquidity_score = (100 / AUM_Cr) + (10 / AvgDailyVolume_Cr) + BidAskSpread_%`.
- **Two-Stage Screening (`etf_scorecards`):**
  1. **Hard Exclusions:** Any ETF failing configurable `ComplianceRule` thresholds (`ETF_MIN_AUM_CR=500`, `ETF_MIN_AVG_VOLUME_CR=0.5`, `ETF_MAX_SPREAD_PCT=1.0`, `ETF_MAX_TRACKING_ERROR_PCT=2.0`, `zero_volume_flag`, or `counterparty_risk_flag`) is marked `EXCLUDED` and blocked from new portfolios/proposals when `ENFORCE_ETF_EXCLUSION_GATE=true`.
  2. **Composite Fit Rank:** Eligible ETFs are ranked by composite cost and liquidity efficiency with human-readable rationale strings.

## 2. Client Risk Profiling & Guardrails
- **Risk Capacity vs. Risk Appetite:** Questionnaire (`POST /api/v1/clients/{id}/profile`) captures goals, horizon (years), liquidity need, monthly income/expenses, existing assets/liabilities, emergency fund months, loss tolerance (%), and investing experience.
- **Classification & Illustrative Scenarios:**
  - `CONSERVATIVE`: Horizon `< 5` years, loss tolerance `<= 10%`, high liquidity need, fixed-income dominance, or composite/capacity `< 55/50`. Guardrails: Equity `<= 60%`, Tactical Momentum ETF `<= 10%`. Illustrative non-guaranteed scenario: `5-7% p.a.`.
  - `MODERATELY_CONSERVATIVE`: Longer horizon & higher capacity/appetite. Guardrails: Equity `<= 80%`, Tactical Momentum ETF `<= 20%`. Illustrative non-guaranteed scenario: `7-9% p.a.`.
- **Programmatic Enforcement:** `validate_risk_profile_guardrails` rejects portfolio allocations and proposals exceeding the client's equity or tactical ETF ceiling (`RISK_PROFILE_EQUITY_CAP_EXCEEDED`, `RISK_PROFILE_TACTICAL_CAP_EXCEEDED`).

## 3. Portfolio Risk Monitoring & Review Cadence
- **Continuous Metrics:** `high_water_mark_inr`, `current_drawdown_pct = (HWM - LastValue) / HWM * 100`, 30-day annualized volatility, and benchmark tracking error (`DEMO-ETF-EQ-001` proxy).
- **Configurable Alerts (`portfolio_alerts`):** Drawdown `>= 10%` (`REVIEW_REQUIRED`), Drawdown `>= 20%` (`HIGH`), and 30d volatility `>= 22%` generate alerts and staff notifications. Zero automated trades are ever placed.
- **Review Cadence:** Monthly internal reviews (`PortfolioReviewLog`) and SEBI-aligned quarterly client statements (`StatementReport`) enriched with risk profile and drawdown monitoring summaries.

## 4. Quantitative Momentum Signal & Backtesting Sanity Note
- **Indicators:** Computed over 260+ daily `InstrumentPrice` closes: `SMA(50)`, `SMA(200)`, `MACD(12, 26, 9)` + histogram, `RSI(14)`, `ADX(14)` with `+DI / -DI`, and 3M (63d) / 6M (126d) / 12M (252d) returns.
- **Composite Score (0–100):** Transparent point allocation across trend regime (`Price > 200-DMA`: +20), golden cross (`SMA50 > SMA200`: +15), MACD (+15), ADX/DI (+15), 6M return (+15), 12M return (+10), and 3M/RSI (+10). Threshold `MOMENTUM_EXIT_THRESHOLD_SCORE = 50`.
- **Safe Failure:** If fewer than 200 daily bars are available, returns `DATA_UNAVAILABLE` rather than a fabricated score.
- **Signals:** `BUY_HOLD`, `HOLD`, `WEAK`, and `EXIT_RECOMMENDED` (when `score < 50` and `price < 200-DMA`). All rebalancing remains strictly non-discretionary.
- **Backtesting Sanity Methodology (Research Reference):** Before adopting any momentum threshold in production, offline validation should:
  1. Enforce strict **point-in-time / no look-ahead** evaluation (using only closes `<= t` to decide signal at `t`, executing at `t+1` close/VWAP).
  2. Include **transaction costs & slippage** (STT, brokerage, bid-ask spread from `etf_universe`, and impact cost).
  3. Measure **annualized turnover, Sharpe/Sortino ratio, maximum drawdown, and after-fee CAGR** relative to a buy-and-hold `NIFTY50` / `DEMO-ETF-EQ-001` benchmark across multiple market regimes (bull, sideways, crash).
