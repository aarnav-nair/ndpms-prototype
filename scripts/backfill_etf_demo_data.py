"""Safe, additive-only backfill for ETF demo instruments, universe metadata, scorecards, and 260-day synthetic prices.

Does NOT delete, truncate, or modify existing users, clients, portfolios, orders, or audit logs.
Usage:
    python scripts/backfill_etf_demo_data.py --dry-run
    python scripts/backfill_etf_demo_data.py
"""

import argparse
from datetime import timedelta
from decimal import Decimal
import json
import math
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.database import SessionLocal, utc_now  # noqa: E402
from app.models import (  # noqa: E402
    ComplianceRule,
    EtfScorecard,
    EtfUniverseDetail,
    Instrument,
    InstrumentPrice,
)
from app.services.etf_selection_service import evaluate_etf  # noqa: E402

NEW_ETF_RULES = [
    (
        "ETF_MIN_AUM_CR",
        "ETF Minimum AUM (INR Cr)",
        "500.0000",
        "ETF Due Diligence: Tradability Baseline",
    ),
    (
        "ETF_MIN_AVG_VOLUME_CR",
        "ETF Min Average Daily Volume (INR Cr)",
        "0.5000",
        "ETF Due Diligence: Market Liquidity Floor",
    ),
    (
        "ETF_MAX_TRACKING_ERROR_PCT",
        "ETF Max Tracking Error (%)",
        "2.0000",
        "ETF Due Diligence: Efficiency Ceiling",
    ),
    (
        "ETF_MAX_SPREAD_PCT",
        "ETF Max Bid-Ask Spread (%)",
        "1.0000",
        "ETF Due Diligence: Execution Cost Guard",
    ),
    (
        "ETF_MAX_CONCENTRATION_PCT",
        "ETF Max Top-10 Index Concentration (%)",
        "75.0000",
        "ETF Due Diligence: Diversification Guard",
    ),
    (
        "ETF_MAX_PREMIUM_DISCOUNT_PCT",
        "ETF Max iNAV Premium/Discount (%)",
        "1.5000",
        "ETF Due Diligence: Fair-Value Dislocation",
    ),
    (
        "ENFORCE_ETF_EXCLUSION_GATE",
        "Block Excluded ETFs in Portfolios & Proposals",
        "true",
        "ETF Selection Governance Gate",
    ),
    (
        "RISK_CONSERVATIVE_MAX_HORIZON_YRS",
        "Conservative Profile Max Horizon Threshold (Years)",
        "5",
        "Suitability Profiling Assumption",
    ),
    (
        "RISK_CONSERVATIVE_MAX_EQUITY_PCT",
        "Conservative Max Equity Exposure (%)",
        "60.0000",
        "Risk Guardrail: Capital Preservation",
    ),
    (
        "RISK_MODCON_MAX_EQUITY_PCT",
        "Moderately Conservative Max Equity Exposure (%)",
        "80.0000",
        "Risk Guardrail: Balanced Caution",
    ),
    (
        "RISK_CONSERVATIVE_MAX_TACTICAL_PCT",
        "Conservative Max Tactical Momentum ETF (%)",
        "10.0000",
        "Risk Guardrail: Satellite Cap",
    ),
    (
        "RISK_MODCON_MAX_TACTICAL_PCT",
        "Moderately Conservative Max Tactical Momentum ETF (%)",
        "20.0000",
        "Risk Guardrail: Satellite Cap",
    ),
    (
        "ENFORCE_RISK_PROFILE_CAPS",
        "Enforce Client Risk Profile Equity/Tactical Caps",
        "true",
        "Non-Discretionary Suitability Control",
    ),
    (
        "MONITOR_DRAWDOWN_REVIEW_PCT",
        "Portfolio Drawdown Review Trigger (%)",
        "10.0000",
        "Ongoing Portfolio Risk Monitoring Policy",
    ),
    (
        "MONITOR_DRAWDOWN_HIGH_RISK_PCT",
        "Portfolio Drawdown High-Risk Alert (%)",
        "20.0000",
        "Ongoing Portfolio Risk Escalation Policy",
    ),
    (
        "MONITOR_VOLATILITY_ALERT_PCT",
        "30-Day Annualized Volatility Alert Threshold (%)",
        "22.0000",
        "Portfolio Risk Monitoring Policy",
    ),
    (
        "MOMENTUM_EXIT_THRESHOLD_SCORE",
        "ETF Momentum Exit Alert Score Threshold (0-100)",
        "50",
        "Quantitative Momentum Signal Policy",
    ),
]

ETF_INSTRUMENT_SPECS = [
    (
        "DEMO-ETF-SENSEX-001",
        "Demo Sensex 30 ETF",
        "ETF",
        "Large Cap Index ETF",
        "Demo Sovereign ETF AMC",
        False,
        False,
        False,
        "ETF_EXCHANGE_SIMULATOR",
        "HIGH",
        Decimal("1000.0000"),
        1,
        Decimal("0.0500"),
        Decimal("820.0000"),
    ),
    (
        "DEMO-ETF-MOM-001",
        "Demo Alpha Momentum 30 ETF",
        "ETF",
        "Tactical Momentum Equity",
        "Demo Quant ETF AMC",
        False,
        False,
        False,
        "ETF_EXCHANGE_SIMULATOR",
        "HIGH",
        Decimal("1000.0000"),
        1,
        Decimal("0.2800"),
        Decimal("185.0000"),
    ),
    (
        "DEMO-ETF-SMALL-001",
        "Demo Thin-Liquidity Smallcap ETF",
        "ETF",
        "Small Cap Equity ETF",
        "Demo Boutique ETF AMC",
        False,
        False,
        False,
        "ETF_EXCHANGE_SIMULATOR",
        "VERY_HIGH",
        Decimal("1000.0000"),
        1,
        Decimal("0.4200"),
        Decimal("112.0000"),
    ),
]

ETF_META_SPECS = [
    (
        "DEMO-ETF-EQ-001",
        "INF999D01EQ1",
        "DEMOEQETF",
        "EQUITY",
        "Nifty 50 TRI (Synthetic)",
        "Demo Index ETF AMC",
        "PHYSICAL_FULL",
        Decimal("4063.0000"),
        Decimal("16.5000"),
        Decimal("0.0400"),
        Decimal("0.0800"),
        Decimal("-0.0500"),
        Decimal("247.9000"),
        Decimal("57.2000"),
        {"Financials": 33.4, "IT": 14.1, "Energy": 11.8, "Consumer": 12.2},
        False,
        False,
        False,
        Decimal("248.0000"),
        "UPTREND",
    ),
    (
        "DEMO-ETF-SENSEX-001",
        "INF999D01SN1",
        "DEMOSENSEX",
        "EQUITY",
        "BSE Sensex TRI (Synthetic)",
        "Demo Sovereign ETF AMC",
        "PHYSICAL_FULL",
        Decimal("6250.0000"),
        Decimal("12.8000"),
        Decimal("0.0300"),
        Decimal("0.0600"),
        Decimal("-0.0300"),
        Decimal("819.8500"),
        Decimal("62.0000"),
        {"Financials": 38.0, "IT": 16.5, "Energy": 12.0, "Autos": 8.5},
        False,
        False,
        False,
        Decimal("820.0000"),
        "UPTREND",
    ),
    (
        "DEMO-ETF-GOLD-001",
        "INF999D01GL1",
        "DEMOGOLD",
        "COMMODITY",
        "LBMA Domestic Gold Spot (Synthetic)",
        "Demo Bullion AMC",
        "PHYSICAL_BULLION",
        Decimal("2150.0000"),
        Decimal("6.4000"),
        Decimal("0.1200"),
        Decimal("0.2200"),
        Decimal("-0.1800"),
        Decimal("74.4200"),
        Decimal("100.0000"),
        {"Physical Gold Bullion": 100.0},
        False,
        False,
        False,
        Decimal("74.5000"),
        "MILD_UP",
    ),
    (
        "DEMO-ETF-MOM-001",
        "INF999D01MM1",
        "DEMOMOM30",
        "EQUITY",
        "Nifty200 Momentum 30 (Synthetic)",
        "Demo Quant ETF AMC",
        "PHYSICAL_FULL",
        Decimal("1420.0000"),
        Decimal("4.1000"),
        Decimal("0.1800"),
        Decimal("0.3100"),
        Decimal("-0.2400"),
        Decimal("184.8000"),
        Decimal("54.5000"),
        {"Industrials": 24.0, "Financials": 22.0, "Pharma": 18.0, "IT": 15.0},
        False,
        False,
        True,
        Decimal("185.0000"),
        "MOM_EXIT",
    ),
    (
        "DEMO-ETF-SMALL-001",
        "INF999D01SM1",
        "DEMOSMALL",
        "EQUITY",
        "Nifty Smallcap 250 (Synthetic)",
        "Demo Boutique ETF AMC",
        "PHYSICAL_SAMPLING",
        Decimal("50.0000"),
        Decimal("0.0200"),
        Decimal("1.5000"),
        Decimal("2.4500"),
        Decimal("-1.1000"),
        Decimal("109.9000"),
        Decimal("28.0000"),
        {"Industrials": 21.0, "Materials": 18.0, "Chemicals": 14.0},
        False,
        False,
        False,
        Decimal("112.0000"),
        "MOM_EXIT",
    ),
]


def _generate_260_day_prices(end_px: float, mode: str) -> list[float]:
    bars = 260
    prices_out: list[float] = []
    for idx in range(bars):
        t = idx / (bars - 1)
        wave = math.sin(idx * 0.22) * 0.012 + math.cos(idx * 0.09) * 0.008
        if mode == "UPTREND":
            base = end_px * (0.78 + 0.22 * t)
            val = base * (1.0 + wave * 0.7)
        elif mode == "MOM_EXIT":
            if idx < 185:
                sub_t = idx / 184.0
                base = end_px * (0.96 + 0.26 * sub_t)
            else:
                sub_t = (idx - 185) / (bars - 1 - 185)
                base = end_px * (1.22 - 0.22 * sub_t)
            val = base * (1.0 + wave * 0.5)
        else:
            base = end_px * (0.86 + 0.14 * t)
            val = base * (1.0 + wave * 0.6)
        prices_out.append(val)
    prices_out[-1] = end_px
    return prices_out


def backfill_etfs(db: Session, *, dry_run: bool = False) -> dict:
    now = utc_now()
    stats = {
        "dry_run": dry_run,
        "rules_added": 0,
        "instruments_added": 0,
        "price_bars_added": 0,
        "universe_details_added": 0,
        "scorecards_evaluated": 0,
    }

    for code, name, thresh, cite in NEW_ETF_RULES:
        if not db.scalar(select(ComplianceRule).where(ComplianceRule.code == code)):
            db.add(
                ComplianceRule(
                    code=code,
                    name=name,
                    threshold_value=thresh,
                    source_citation=cite,
                    is_enabled=True,
                )
            )
            stats["rules_added"] += 1

    for (
        code,
        name,
        itype,
        cat,
        amc,
        direct,
        assoc,
        sif,
        chan,
        risk,
        min_ord,
        lot,
        ter,
        _px,
    ) in ETF_INSTRUMENT_SPECS:
        if not db.scalar(select(Instrument).where(Instrument.code == code)):
            db.add(
                Instrument(
                    code=code,
                    name=name,
                    instrument_type=itype,
                    product_category=cat,
                    amc_name=amc,
                    plan_type="DIRECT" if direct else "EXCHANGE",
                    is_direct_plan=direct,
                    is_associate_amc=assoc,
                    is_sif=sif,
                    execution_channel=chan,
                    risk_label=risk,
                    min_order_inr=min_ord,
                    lot_size=lot,
                    expense_ratio_pct=ter,
                    is_active=True,
                    is_synthetic=True,
                )
            )
            stats["instruments_added"] += 1
    db.flush()

    for (
        ecode,
        isin,
        ticker,
        aclass,
        p_idx,
        prov,
        rep,
        aum,
        vol,
        spread,
        te,
        td,
        inav,
        conc,
        sec,
        cpty,
        zv,
        tac,
        default_px,
        mode,
    ) in ETF_META_SPECS:
        inst = db.scalar(select(Instrument).where(Instrument.code == ecode))
        if not inst:
            continue

        existing_price_count = (
            db.scalar(
                select(func.count(InstrumentPrice.id)).where(
                    InstrumentPrice.instrument_id == inst.id
                )
            )
            or 0
        )
        if existing_price_count < 200:
            existing_dates = {
                dt.date()
                for dt in db.scalars(
                    select(InstrumentPrice.priced_at).where(
                        InstrumentPrice.instrument_id == inst.id
                    )
                ).all()
            }
            series = _generate_260_day_prices(float(default_px), mode)
            for idx, pval in enumerate(series):
                days_ago = (len(series) - 1) - idx
                ts = (
                    (now - timedelta(hours=2))
                    if days_ago == 0
                    else (now - timedelta(days=days_ago, hours=6))
                )
                if ts.date() in existing_dates:
                    continue
                db.add(
                    InstrumentPrice(
                        instrument_id=inst.id,
                        nav_or_price_inr=Decimal(f"{pval:.4f}"),
                        source_label="SYNTHETIC_HISTORY" if days_ago > 0 else "SYNTHETIC_DEMO_FEED",
                        priced_at=ts,
                    )
                )
                stats["price_bars_added"] += 1

        if not db.scalar(
            select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == inst.id)
        ):
            db.add(
                EtfUniverseDetail(
                    instrument_id=inst.id,
                    isin=isin,
                    ticker=ticker,
                    asset_class=aclass,
                    primary_index=p_idx,
                    provider=prov,
                    replication_method=rep,
                    aum_cr=aum,
                    avg_daily_volume_cr=vol,
                    bid_ask_spread_pct=spread,
                    tracking_error_pct=te,
                    tracking_diff_pct=td,
                    inav_inr=inav,
                    top10_concentration_pct=conc,
                    sector_weights_json=json.dumps(sec),
                    counterparty_risk_flag=cpty,
                    zero_volume_flag=zv,
                    is_tactical_momentum=tac,
                )
            )
            stats["universe_details_added"] += 1
            db.flush()

        if not db.scalar(select(EtfScorecard).where(EtfScorecard.instrument_id == inst.id)):
            evaluate_etf(db, inst.id)
            stats["scorecards_evaluated"] += 1

    if dry_run:
        db.rollback()
    else:
        db.commit()
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Additive-only ETF demo data backfill.")
    parser.add_argument("--dry-run", action="store_true", help="Preview counts without committing.")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        res = backfill_etfs(db, dry_run=args.dry_run)
        print(f"Backfill result: {res}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
