"""Seed synthetic demo data into the ND-PMS / PRIM database (idempotent)."""
from datetime import timedelta
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
API_DIR = REPO_ROOT / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.database import SessionLocal, utc_now  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    Agreement,
    AgreementAcceptance,
    AgreementVersion,
    CashLedgerEntry,
    Client,
    ClientContact,
    ClientInstruction,
    ComplianceAlert,
    ComplianceRule,
    Execution,
    FeeCalculation,
    FeeLedgerEntry,
    FeeSchedule,
    Grievance,
    GrievanceEvent,
    Holding,
    Instrument,
    InstrumentPrice,
    InvestmentMandate,
    KycCase,
    KycDocument,
    EtfUniverseDetail,
    MandateVersion,
    Order,
    PortfolioReviewLog,
    OrderEvent,
    Portfolio,
    PortfolioAllocation,
    Proposal,
    ProposalLine,
    ProposalVersion,
    RiskProfile,
    Role,
    SystemSetting,
    User,
    UserRole,
    ValuationSnapshot,
)
from app.services.audit_service import record_audit_event  # noqa: E402
from app.services.etf_selection_service import evaluate_etf  # noqa: E402
from app.services.momentum_service import compute_and_persist_instrument_momentum  # noqa: E402
from app.services.monitoring_service import recompute_portfolio_metrics, scan_portfolio_alerts  # noqa: E402
from app.services.statement_service import generate_portfolio_statement  # noqa: E402

DEMO_PASSWORD = "DemoUser@2026!"


def seed_all(db: Session) -> dict:
    if db.scalar(select(User).where(User.email == "admin@demo-prim.local")):
        return {"status": "already_seeded"}

    now = utc_now()

    # 1. Roles
    roles: dict[str, Role] = {}
    for name, desc in [
        ("ADMIN", "Platform administrator & rule configuration"),
        ("OPERATIONS", "Client onboarding, KYC verification, order conversion & execution simulation"),
        ("PORTFOLIO_MANAGER", "Instrument catalog, portfolio builder, versioned proposals"),
        ("COMPLIANCE", "Prudential alerts, grievances, read-only audit oversight"),
        ("INVESTOR", "Simulated investor portal (own data only)"),
    ]:
        role = Role(name=name, description=desc)
        db.add(role)
        roles[name] = role
    db.flush()

    # 2. Users
    def _make_user(email: str, full_name: str, role_name: str) -> User:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(DEMO_PASSWORD),
            is_active=True,
            is_synthetic=True,
        )
        db.add(u)
        db.flush()
        db.add(UserRole(user_id=u.id, role_id=roles[role_name].id))
        return u

    admin = _make_user("admin@demo-prim.local", "Ananya Deshmukh (Demo Admin)", "ADMIN")
    ops = _make_user("ops@demo-prim.local", "Vikram Joshi (Demo Ops)", "OPERATIONS")
    pm = _make_user("pm@demo-prim.local", "Siddharth Rao (Demo PM)", "PORTFOLIO_MANAGER")
    comp = _make_user("compliance@demo-prim.local", "Meera Iyer (Demo Compliance)", "COMPLIANCE")
    inv1_user = _make_user("aarav.mehta@demo-investor.local", "Aarav Mehta (Demo Investor)", "INVESTOR")
    inv2_user = _make_user("priya.nair@demo-investor.local", "Priya Nair (Demo Investor)", "INVESTOR")
    inv3_user = _make_user("rohan.kulkarni@demo-investor.local", "Rohan Kulkarni (Demo Investor)", "INVESTOR")

    # 3. System Settings & Compliance Rules
    for k, v, d in [
        ("DEMO_MODE", "true", "Enforces synthetic demo banner and blocks external rails"),
        ("ALLOW_SIF_IN_MVP", "false", "Excludes Specialized Investment Funds (SIFs) in MF/ETF MVP scope"),
        ("CONSENT_MODEL", "PER_ORDER", "Conservative ND-PMS consent: explicit per-proposal/per-order approval"),
        ("DISPLAY_TIMEZONE", "Asia/Kolkata", "IST display timezone for all UI surfaces"),
    ]:
        db.add(SystemSetting(key=k, value=v, description=d, updated_by_user_id=admin.id))

    for code, name, thresh, cite in [
        ("MIN_CLIENT_INVESTMENT_INR", "Minimum PRIM Client Investment (INR)", "2500000.0000", "SEBI (PM) Regs 2026 Reg 33(1)"),
        ("MAX_ASSOCIATE_AMC_PCT", "Associate/Group AMC Exposure Cap (%)", "25.0000", "SEBI PR 59/2026 1.2.1.5.2(v) [Circular Awaited]"),
        ("MAX_PRIM_FIXED_FEE_PCT", "PRIM Fixed Management Fee Cap (% p.a.)", "1.0000", "SEBI PR 59/2026 1.2.1.5.2(vi) [Circular Awaited]"),
        ("DIRECT_PLAN_ONLY", "Direct Mutual Fund Plans Only", "true", "SEBI (PM) Regs 2026 Reg 17(1)(g) & Reg 32"),
        ("ALLOW_SIF_INSTRUMENTS", "Allow SIF Instruments (Future Scope)", "false", "Employer Scope: MF Direct & ETF Only"),
        ("ETF_MIN_AUM_CR", "ETF Minimum AUM (INR Cr)", "500.0000", "ETF Due Diligence: Tradability Baseline"),
        ("ETF_MIN_AVG_VOLUME_CR", "ETF Min Average Daily Volume (INR Cr)", "0.5000", "ETF Due Diligence: Market Liquidity Floor"),
        ("ETF_MAX_TRACKING_ERROR_PCT", "ETF Max Tracking Error (%)", "2.0000", "ETF Due Diligence: Efficiency Ceiling"),
        ("ETF_MAX_SPREAD_PCT", "ETF Max Bid-Ask Spread (%)", "1.0000", "ETF Due Diligence: Execution Cost Guard"),
        ("ETF_MAX_CONCENTRATION_PCT", "ETF Max Top-10 Index Concentration (%)", "75.0000", "ETF Due Diligence: Diversification Guard"),
        ("ETF_MAX_PREMIUM_DISCOUNT_PCT", "ETF Max iNAV Premium/Discount (%)", "1.5000", "ETF Due Diligence: Fair-Value Dislocation"),
        ("ENFORCE_ETF_EXCLUSION_GATE", "Block Excluded ETFs in Portfolios & Proposals", "true", "ETF Selection Governance Gate"),
        ("RISK_CONSERVATIVE_MAX_HORIZON_YRS", "Conservative Profile Max Horizon Threshold (Years)", "5", "Suitability Profiling Assumption"),
        ("RISK_CONSERVATIVE_MAX_EQUITY_PCT", "Conservative Max Equity Exposure (%)", "60.0000", "Risk Guardrail: Capital Preservation"),
        ("RISK_MODCON_MAX_EQUITY_PCT", "Moderately Conservative Max Equity Exposure (%)", "80.0000", "Risk Guardrail: Balanced Caution"),
        ("RISK_CONSERVATIVE_MAX_TACTICAL_PCT", "Conservative Max Tactical Momentum ETF (%)", "10.0000", "Risk Guardrail: Satellite Cap"),
        ("RISK_MODCON_MAX_TACTICAL_PCT", "Moderately Conservative Max Tactical Momentum ETF (%)", "20.0000", "Risk Guardrail: Satellite Cap"),
        ("ENFORCE_RISK_PROFILE_CAPS", "Enforce Client Risk Profile Equity/Tactical Caps", "true", "Non-Discretionary Suitability Control"),
        ("MONITOR_DRAWDOWN_REVIEW_PCT", "Portfolio Drawdown Review Trigger (%)", "10.0000", "Ongoing Portfolio Risk Monitoring Policy"),
        ("MONITOR_DRAWDOWN_HIGH_RISK_PCT", "Portfolio Drawdown High-Risk Alert (%)", "20.0000", "Ongoing Portfolio Risk Escalation Policy"),
        ("MONITOR_VOLATILITY_ALERT_PCT", "30-Day Annualized Volatility Alert Threshold (%)", "22.0000", "Portfolio Risk Monitoring Policy"),
        ("MOMENTUM_EXIT_THRESHOLD_SCORE", "ETF Momentum Exit Alert Score Threshold (0-100)", "50", "Quantitative Momentum Signal Policy"),
    ]:
        db.add(ComplianceRule(code=code, name=name, threshold_value=thresh, source_citation=cite, is_enabled=True))

    # 4. Fee Schedules
    sched_std = FeeSchedule(
        code="PRIM-STD-075",
        name="Demo PRIM Standard Fixed Fee (0.75% p.a.)",
        fixed_annual_rate_pct=Decimal("0.7500"),
        performance_fee_pct=Decimal("0.0000"),
        upfront_fee_pct=Decimal("0.0000"),
        exit_load_pct=Decimal("0.0000"),
        is_active=True,
        notes="Within PR 59/2026 1.00% fixed cap; 0% upfront (Reg 15(3)(b)); 0% PMS exit load.",
    )
    sched_hybrid = FeeSchedule(
        code="PRIM-HYB-050",
        name="Demo PRIM Hybrid (0.50% Fixed + 10% Perf over HWM)",
        fixed_annual_rate_pct=Decimal("0.5000"),
        performance_fee_pct=Decimal("10.0000"),
        upfront_fee_pct=Decimal("0.0000"),
        exit_load_pct=Decimal("0.0000"),
        is_active=True,
        notes="Illustrative hybrid model; requires HWM & Reg 34 circular verification.",
    )
    db.add_all([sched_std, sched_hybrid])
    db.flush()

    # 5. Agreements (Demo Templates)
    ag_specs = [
        (
            "DISCLOSURE_DOC",
            "Demo Digital Disclosure Document (PRIM)",
            "STATUTORY_DISCLOSURE",
            "### DEMO DISCLOSURE DOCUMENT (SYNTHETIC)\n\nPrepared for local workflow demonstration only. Not CA-certified or filed with SEBI. Highlights risks of Mutual Fund Direct Plans and ETFs, zero upfront fees, and no guaranteed returns.",
        ),
        (
            "MITC",
            "Demo Most Important Terms & Conditions (MITC)",
            "CLIENT_CHARTER",
            "### DEMO MITC (SYNTHETIC)\n\n1. Non-Discretionary Model: Orders execute only after explicit client approval.\n2. Direct Plans Only: Zero MF distribution commissions.\n3. Minimum Investment Reference: ₹25,00,000 under PRIM (Reg 33(1)).",
        ),
        (
            "IMA",
            "Demo Non-Discretionary PRIM Investment Management Agreement",
            "INVESTMENT_AGREEMENT",
            "### DEMO NON-DISCRETIONARY IMA (SYNTHETIC)\n\nBased on Third Schedule outline of SEBI (Portfolio Managers) Regulations, 2026. Not a binding legal contract. Client retains approval over every proposed transaction.",
        ),
    ]
    ag_versions: list[AgreementVersion] = []
    for code, title, cat, md in ag_specs:
        ag = Agreement(code=code, title=title, category=cat)
        db.add(ag)
        db.flush()
        av = AgreementVersion(
            agreement_id=ag.id,
            version_no=1,
            content_markdown=md,
            content_hash=hashlib.sha256(md.encode("utf-8")).hexdigest(),
            effective_from=now - timedelta(days=30),
        )
        db.add(av)
        ag_versions.append(av)
    db.flush()

    # 6. Synthetic Instruments (DEMO-*)
    inst_specs = [
        ("DEMO-MF-EQ-001", "Demo Broad Market Index Fund (Direct)", "INDEX_FUND_DIRECT", "Large Cap Index", "Demo Vanguard-Style AMC", True, False, False, "MUTUAL_FUND_RTA_SIMULATOR", "MODERATELY_HIGH", Decimal("5000.0000"), 1, Decimal("0.1800"), Decimal("142.5000")),
        ("DEMO-MF-DEBT-001", "Demo Short Duration Fund (Direct)", "MF_DIRECT", "Short Duration Debt", "Demo Sovereign AMC", True, False, False, "MUTUAL_FUND_RTA_SIMULATOR", "LOW_TO_MODERATE", Decimal("5000.0000"), 1, Decimal("0.2800"), Decimal("48.2500")),
        ("DEMO-MF-FLEX-001", "Demo Associate Flexi Cap Fund (Direct)", "MF_DIRECT", "Flexi Cap Equity", "Demo Group Associate AMC", True, True, False, "MUTUAL_FUND_RTA_SIMULATOR", "HIGH", Decimal("5000.0000"), 1, Decimal("0.4500"), Decimal("86.4000")),
        ("DEMO-ETF-EQ-001", "Demo Broad Market ETF", "ETF", "Nifty-Style Equity ETF", "Demo Index ETF AMC", False, False, False, "ETF_EXCHANGE_SIMULATOR", "HIGH", Decimal("1000.0000"), 1, Decimal("0.0700"), Decimal("248.0000")),
        ("DEMO-ETF-GOLD-001", "Demo Gold ETF", "ETF", "Commodity Gold ETF", "Demo Bullion AMC", False, False, False, "ETF_EXCHANGE_SIMULATOR", "MODERATE", Decimal("1000.0000"), 1, Decimal("0.3500"), Decimal("74.5000")),
        ("DEMO-ETF-SENSEX-001", "Demo Sensex 30 ETF", "ETF", "Large Cap Index ETF", "Demo Sovereign ETF AMC", False, False, False, "ETF_EXCHANGE_SIMULATOR", "HIGH", Decimal("1000.0000"), 1, Decimal("0.0500"), Decimal("820.0000")),
        ("DEMO-ETF-MOM-001", "Demo Alpha Momentum 30 ETF", "ETF", "Tactical Momentum Equity", "Demo Quant ETF AMC", False, False, False, "ETF_EXCHANGE_SIMULATOR", "HIGH", Decimal("1000.0000"), 1, Decimal("0.2800"), Decimal("185.0000")),
        ("DEMO-ETF-SMALL-001", "Demo Thin-Liquidity Smallcap ETF", "ETF", "Small Cap Equity ETF", "Demo Boutique ETF AMC", False, False, False, "ETF_EXCHANGE_SIMULATOR", "VERY_HIGH", Decimal("1000.0000"), 1, Decimal("0.4200"), Decimal("112.0000")),
        ("DEMO-SIF-EQ-001", "Demo Long-Short SIF (Future Scope)", "SIF", "Specialized Investment Fund", "Demo Alpha AMC", True, False, True, "MUTUAL_FUND_RTA_SIMULATOR", "VERY_HIGH", Decimal("1000000.0000"), 1, Decimal("0.9000"), Decimal("105.0000")),
    ]
    instruments: dict[str, Instrument] = {}

    def _seed_price_history(inst: Instrument, latest_px: Decimal, mode: str) -> None:
        bars = 260
        end_px = float(latest_px)
        prices_out: list[float] = []
        for idx in range(bars):
            t = idx / (bars - 1)  # 0.0 -> 1.0 (oldest -> newest)
            wave = math.sin(idx * 0.22) * 0.012 + math.cos(idx * 0.09) * 0.008
            if mode == "UPTREND":
                base = end_px * (0.78 + 0.22 * t)
                val = base * (1.0 + wave * 0.7)
            elif mode == "STEADY_DEBT":
                base = end_px * (0.935 + 0.065 * t)
                val = base * (1.0 + wave * 0.1)
            elif mode == "MOM_EXIT":
                # Rallied first 185 days to peak ~1.22x end_px, then pulled back below 200-DMA
                if idx < 185:
                    sub_t = idx / 184.0
                    base = end_px * (0.96 + 0.26 * sub_t)
                else:
                    sub_t = (idx - 185) / (bars - 1 - 185)
                    base = end_px * (1.22 - 0.22 * sub_t)
                val = base * (1.0 + wave * 0.5)
            else:  # MILD_UP
                base = end_px * (0.86 + 0.14 * t)
                val = base * (1.0 + wave * 0.6)
            prices_out.append(val)
        prices_out[-1] = end_px

        for idx, pval in enumerate(prices_out):
            days_ago = (bars - 1) - idx
            ts = (now - timedelta(hours=2)) if days_ago == 0 else (now - timedelta(days=days_ago, hours=6))
            db.add(
                InstrumentPrice(
                    instrument_id=inst.id,
                    nav_or_price_inr=Decimal(f"{pval:.4f}"),
                    source_label="SYNTHETIC_HISTORY" if days_ago > 0 else "SYNTHETIC_DEMO_FEED",
                    priced_at=ts,
                )
            )

    history_modes = {
        "DEMO-MF-EQ-001": "UPTREND",
        "DEMO-MF-DEBT-001": "STEADY_DEBT",
        "DEMO-MF-FLEX-001": "MILD_UP",
        "DEMO-ETF-EQ-001": "UPTREND",
        "DEMO-ETF-GOLD-001": "MILD_UP",
        "DEMO-ETF-SENSEX-001": "UPTREND",
        "DEMO-ETF-MOM-001": "MOM_EXIT",
        "DEMO-ETF-SMALL-001": "MOM_EXIT",
        "DEMO-SIF-EQ-001": "MILD_UP",
    }

    for code, name, itype, cat, amc, direct, assoc, sif, chan, risk, min_ord, lot, ter, px in inst_specs:
        inst = Instrument(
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
        db.add(inst)
        db.flush()
        _seed_price_history(inst, px, history_modes.get(code, "MILD_UP"))
        instruments[code] = inst
    db.flush()

    etf_meta_specs = [
        ("DEMO-ETF-EQ-001", "INF999D01EQ1", "DEMOEQETF", "EQUITY", "Nifty 50 TRI (Synthetic)", "Demo Index ETF AMC", "PHYSICAL_FULL", Decimal("4063.0000"), Decimal("16.5000"), Decimal("0.0400"), Decimal("0.0800"), Decimal("-0.0500"), Decimal("247.9000"), Decimal("57.2000"), {"Financials": 33.4, "IT": 14.1, "Energy": 11.8, "Consumer": 12.2}, False, False, False),
        ("DEMO-ETF-SENSEX-001", "INF999D01SN1", "DEMOSENSEX", "EQUITY", "BSE Sensex TRI (Synthetic)", "Demo Sovereign ETF AMC", "PHYSICAL_FULL", Decimal("6250.0000"), Decimal("12.8000"), Decimal("0.0300"), Decimal("0.0600"), Decimal("-0.0300"), Decimal("819.8500"), Decimal("62.0000"), {"Financials": 38.0, "IT": 16.5, "Energy": 12.0, "Autos": 8.5}, False, False, False),
        ("DEMO-ETF-GOLD-001", "INF999D01GL1", "DEMOGOLD", "COMMODITY", "LBMA Domestic Gold Spot (Synthetic)", "Demo Bullion AMC", "PHYSICAL_BULLION", Decimal("2150.0000"), Decimal("6.4000"), Decimal("0.1200"), Decimal("0.2200"), Decimal("-0.1800"), Decimal("74.4200"), Decimal("100.0000"), {"Physical Gold Bullion": 100.0}, False, False, False),
        ("DEMO-ETF-MOM-001", "INF999D01MM1", "DEMOMOM30", "EQUITY", "Nifty200 Momentum 30 (Synthetic)", "Demo Quant ETF AMC", "PHYSICAL_FULL", Decimal("1420.0000"), Decimal("4.1000"), Decimal("0.1800"), Decimal("0.3100"), Decimal("-0.2400"), Decimal("184.8000"), Decimal("54.5000"), {"Industrials": 24.0, "Financials": 22.0, "Pharma": 18.0, "IT": 15.0}, False, False, True),
        ("DEMO-ETF-SMALL-001", "INF999D01SM1", "DEMOSMALL", "EQUITY", "Nifty Smallcap 250 (Synthetic)", "Demo Boutique ETF AMC", "PHYSICAL_SAMPLING", Decimal("50.0000"), Decimal("0.0200"), Decimal("1.5000"), Decimal("2.4500"), Decimal("-1.1000"), Decimal("109.9000"), Decimal("28.0000"), {"Industrials": 21.0, "Materials": 18.0, "Chemicals": 14.0}, False, False, False),
    ]
    for (
        ecode, isin, ticker, aclass, p_idx, prov, rep, aum, vol, spread, te, td, inav, conc, sec, cpty, zv, tac
    ) in etf_meta_specs:
        db.add(
            EtfUniverseDetail(
                instrument_id=instruments[ecode].id,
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
    db.flush()
    for ecode in ["DEMO-ETF-EQ-001", "DEMO-ETF-SENSEX-001", "DEMO-ETF-GOLD-001", "DEMO-ETF-MOM-001", "DEMO-ETF-SMALL-001"]:
        evaluate_etf(db, instruments[ecode].id)

    # 7. Clients (3 Synthetic Investors)
    def _create_client(
        code: str,
        user: User,
        pan: str,
        city: str,
        status: str,
        kyc_status: str,
        accept_docs: bool,
        create_mandate: bool,
        risk_cat: str = "MODERATE",
        score: int = 62,
    ) -> tuple[Client, MandateVersion | None]:
        c = Client(
            client_code=code,
            user_id=user.id,
            full_name=user.full_name.replace(" (Demo Investor)", ""),
            client_type="INDIVIDUAL",
            synthetic_pan=pan,
            city=city,
            onboarding_status=status,
            is_accredited_investor=False,
            is_synthetic=True,
        )
        db.add(c)
        db.flush()
        db.add(
            ClientContact(
                client_id=c.id,
                email=user.email,
                phone_masked="+91-98XXX-11001",
                address_line=f"Synthetic Demo Plot 42, {city}",
                is_primary=True,
            )
        )
        kc = KycCase(
            client_id=c.id,
            status=kyc_status,
            pan_verified=(kyc_status == "VERIFIED"),
            kra_checked=(kyc_status == "VERIFIED"),
            aml_screened=(kyc_status == "VERIFIED"),
            bank_verified=(kyc_status == "VERIFIED"),
            demat_verified=(kyc_status == "VERIFIED"),
            reviewer_notes="Synthetic KYC checklist record." if kyc_status == "VERIFIED" else "Pending ops review.",
            reviewed_by_user_id=ops.id if kyc_status == "VERIFIED" else None,
            reviewed_at=(now - timedelta(days=10)) if kyc_status == "VERIFIED" else None,
        )
        db.add(kc)
        db.flush()
        db.add(KycDocument(kyc_case_id=kc.id, doc_type="SYNTHETIC_PAN", synthetic_ref=f"REF-{pan}", status=kyc_status))
        db.add(KycDocument(kyc_case_id=kc.id, doc_type="SYNTHETIC_BANK_PROOF", synthetic_ref=f"BANK-{code}", status=kyc_status))

        is_cons = risk_cat == "CONSERVATIVE"
        db.add(
            RiskProfile(
                client_id=c.id,
                score=score,
                risk_category=risk_cat,
                horizon_years=4 if is_cons else 7,
                investment_objective=(
                    "Capital preservation & inflation-beating income via Direct Debt/Core Index (Demo)"
                    if is_cons
                    else "Long-term wealth compounding via direct MFs and low-cost ETFs (Demo)"
                ),
                liquidity_need="HIGH" if is_cons else "MODERATE",
                goals_json=json.dumps(["CAPITAL_PRESERVATION", "INCOME"] if is_cons else ["BALANCED_GROWTH"]),
                monthly_income_inr=Decimal("180000.0000") if is_cons else Decimal("320000.0000"),
                monthly_expense_inr=Decimal("95000.0000") if is_cons else Decimal("120000.0000"),
                existing_assets_inr=Decimal("4500000.0000") if is_cons else Decimal("8500000.0000"),
                liabilities_inr=Decimal("900000.0000") if is_cons else Decimal("1200000.0000"),
                emergency_fund_months=8 if is_cons else 12,
                loss_tolerance_pct=Decimal("8.0000") if is_cons else Decimal("15.0000"),
                experience_years=2 if is_cons else 6,
                risk_capacity_score=44 if is_cons else 72,
                risk_appetite_score=34 if is_cons else 68,
                expected_return_range=(
                    "5-7% p.a. (illustrative non-guaranteed scenario)"
                    if is_cons
                    else "7-9% p.a. (illustrative non-guaranteed scenario)"
                ),
                max_equity_pct=Decimal("60.0000") if is_cons else Decimal("80.0000"),
                max_tactical_etf_pct=Decimal("10.0000") if is_cons else Decimal("20.0000"),
                guardrail_notes=(
                    "Conservative Guardrails: Equity <= 60%, Tactical ETF <= 10%."
                    if is_cons
                    else "Balanced Guardrails (Demo Baseline)."
                ),
                assessed_by_user_id=pm.id,
                assessed_at=now - timedelta(days=9),
            )
        )

        if accept_docs:
            for av in ag_versions:
                db.add(
                    AgreementAcceptance(
                        client_id=c.id,
                        agreement_version_id=av.id,
                        accepted_by_user_id=user.id,
                        consent_text=f"I acknowledge and accept {av.agreement.title} v{av.version_no} (Demo).",
                        accepted_at=now - timedelta(days=8),
                    )
                )

        mv = None
        if create_mandate:
            m = InvestmentMandate(client_id=c.id, mandate_code=f"MANDATE-{code}")
            db.add(m)
            db.flush()
            mv = MandateVersion(
                mandate_id=m.id,
                version_no=1,
                approval_mode="PER_ORDER",
                min_investment_inr=Decimal("2500000.0000"),
                max_single_instrument_pct=Decimal("50.0000"),
                max_associate_amc_pct=Decimal("25.0000"),
                allowed_channels="MUTUAL_FUND_RTA_SIMULATOR,ETF_EXCHANGE_SIMULATOR",
                allow_sif=False,
                status="ACTIVE",
                accepted_by_investor_at=now - timedelta(days=8),
            )
            db.add(mv)
            db.flush()
        return c, mv

    cli1, mv1 = _create_client("DEMO-CLI-0001", inv1_user, "DEMOP1001A", "Mumbai (Demo)", "ACTIVE", "VERIFIED", True, True, "MODERATE", 64)
    cli2, mv2 = _create_client("DEMO-CLI-0002", inv2_user, "DEMOP2002B", "Bengaluru (Demo)", "ACTIVE", "VERIFIED", True, True, "GROWTH", 78)
    cli3, _ = _create_client("DEMO-CLI-0003", inv3_user, "DEMOP3003C", "Pune (Demo)", "KYC_IN_REVIEW", "IN_REVIEW", False, False, "CONSERVATIVE", 38)

    # 8. Portfolio 1 (Aarav Mehta) — ₹30,00,000 funded, ₹15,00,000 invested (settled), ₹15,00,000 free cash + 1 SUBMITTED proposal awaiting decision
    port1 = Portfolio(
        portfolio_code="PORT-2026-0001",
        client_id=cli1.id,
        mandate_version_id=mv1.id,
        name="Core Index & Debt PRIM (Demo)",
        currency="INR",
        initial_investment_inr=Decimal("3000000.0000"),
        status="ACTIVE",
        created_by_user_id=pm.id,
    )
    db.add(port1)
    db.flush()
    for code, pct in [
        ("DEMO-MF-EQ-001", Decimal("50.0000")),
        ("DEMO-MF-DEBT-001", Decimal("25.0000")),
        ("DEMO-ETF-EQ-001", Decimal("15.0000")),
        ("DEMO-ETF-GOLD-001", Decimal("10.0000")),
    ]:
        db.add(PortfolioAllocation(portfolio_id=port1.id, instrument_id=instruments[code].id, target_pct=pct))

    # Historical settled tranche (₹15L) + remaining ₹15L cash
    db.add(
        CashLedgerEntry(
            client_id=cli1.id,
            portfolio_id=port1.id,
            entry_type="DEPOSIT",
            amount_inr=Decimal("3000000.0000"),
            balance_after_inr=Decimal("3000000.0000"),
            reference_type="SeedDeposit",
            reference_id="SEED-DEP-001",
            description="Initial synthetic client transfer (₹30,00,000)",
            created_at=now - timedelta(days=7),
        )
    )
    # Seed settled holding in DEMO-MF-EQ-001 (₹10L) & DEMO-ETF-EQ-001 (₹5L approx)
    mf_units = Decimal("7142.857100")
    mf_cost = Decimal("1000000.0000")
    etf_units = Decimal("2000.000000")
    etf_cost = Decimal("490000.0000")
    db.add(
        Holding(
            client_id=cli1.id,
            portfolio_id=port1.id,
            instrument_id=instruments["DEMO-MF-EQ-001"].id,
            units=mf_units,
            avg_cost_inr=Decimal("140.0000"),
            invested_cost_inr=mf_cost,
        )
    )
    db.add(
        Holding(
            client_id=cli1.id,
            portfolio_id=port1.id,
            instrument_id=instruments["DEMO-ETF-EQ-001"].id,
            units=etf_units,
            avg_cost_inr=Decimal("245.0000"),
            invested_cost_inr=etf_cost,
        )
    )
    db.add(
        CashLedgerEntry(
            client_id=cli1.id,
            portfolio_id=port1.id,
            entry_type="ORDER_DEBIT",
            amount_inr=Decimal("-1490000.0000"),
            balance_after_inr=Decimal("1510000.0000"),
            reference_type="SeedOrderBatch",
            reference_id="ORD-2026-00001",
            description="Settled Tranche 1: Direct Index MF + Broad Market ETF (Demo)",
            created_at=now - timedelta(days=6),
        )
    )
    db.add(
        ValuationSnapshot(
            client_id=cli1.id,
            portfolio_id=port1.id,
            holdings_value_inr=Decimal("1513857.1368"),
            cash_balance_inr=Decimal("1510000.0000"),
            total_aum_inr=Decimal("3023857.1368"),
            invested_cost_inr=Decimal("1490000.0000"),
            unrealized_pnl_inr=Decimal("23857.1368"),
            valued_at=now - timedelta(hours=1),
        )
    )

    # Seed Proposal PROP-2026-0001 (SUBMITTED, awaiting Aarav's approval)
    prop1 = Proposal(
        proposal_code="PROP-2026-0001",
        portfolio_id=port1.id,
        title="Tranche 2 Deployment: Short Duration Debt & Gold ETF (Demo)",
        current_version_no=1,
        created_by_user_id=pm.id,
    )
    db.add(prop1)
    db.flush()
    pl1 = ProposalLine(
        instrument_id=instruments["DEMO-MF-DEBT-001"].id,
        action="BUY",
        target_allocation_pct=Decimal("70.0000"),
        amount_inr=Decimal("700000.0000"),
        estimated_units=Decimal("14507.772000"),
        assumed_price_inr=Decimal("48.2500"),
        price_timestamp=now - timedelta(hours=2),
        execution_channel="MUTUAL_FUND_RTA_SIMULATOR",
    )
    pl2 = ProposalLine(
        instrument_id=instruments["DEMO-ETF-GOLD-001"].id,
        action="BUY",
        target_allocation_pct=Decimal("30.0000"),
        amount_inr=Decimal("300000.0000"),
        estimated_units=Decimal("4026.000000"),
        assumed_price_inr=Decimal("74.5000"),
        price_timestamp=now - timedelta(hours=2),
        execution_channel="ETF_EXCHANGE_SIMULATOR",
    )
    pv1 = ProposalVersion(
        proposal_id=prop1.id,
        version_no=1,
        mandate_version_id=mv1.id,
        status="SUBMITTED",
        is_rebalance=False,
        rationale="Deploy ₹10,00,000 of available cash into Short Duration Direct Debt (70%) and Gold ETF (30%) for portfolio balance.",
        risk_disclosure_snapshot="DEMO DISCLOSURE: Debt MFs carry interest-rate/credit risk; Gold ETFs track bullion prices. Synthetic demonstration only.",
        fee_impact_snapshot="Configured Demo Rate: 0.75% p.a. (<= 1.00% PR cap), 0% upfront fee.",
        total_proposed_amount_inr=Decimal("1000000.0000"),
        snapshot_hash="seed-prop-2026-0001-v1-sha256",
        proposed_by_user_id=pm.id,
        submitted_at=now - timedelta(hours=1),
        lines=[pl1, pl2],
    )
    db.add(pv1)

    # 9. Portfolio 2 (Priya Nair) — ₹40,00,000 with completed order + alert + fee + grievance + statement
    port2 = Portfolio(
        portfolio_code="PORT-2026-0002",
        client_id=cli2.id,
        mandate_version_id=mv2.id,
        name="Growth Direct MF & ETF PRIM (Demo)",
        currency="INR",
        initial_investment_inr=Decimal("4000000.0000"),
        status="ACTIVE",
        created_by_user_id=pm.id,
    )
    db.add(port2)
    db.flush()
    db.add(PortfolioAllocation(portfolio_id=port2.id, instrument_id=instruments["DEMO-MF-EQ-001"].id, target_pct=Decimal("60.0000")))
    db.add(PortfolioAllocation(portfolio_id=port2.id, instrument_id=instruments["DEMO-MF-FLEX-001"].id, target_pct=Decimal("20.0000")))
    db.add(PortfolioAllocation(portfolio_id=port2.id, instrument_id=instruments["DEMO-ETF-EQ-001"].id, target_pct=Decimal("20.0000")))
    db.add(
        CashLedgerEntry(
            client_id=cli2.id,
            portfolio_id=port2.id,
            entry_type="DEPOSIT",
            amount_inr=Decimal("4000000.0000"),
            balance_after_inr=Decimal("4000000.0000"),
            reference_type="SeedDeposit",
            reference_id="SEED-DEP-002",
            description="Initial synthetic client transfer (₹40,00,000)",
        )
    )
    db.add(
        ValuationSnapshot(
            client_id=cli2.id,
            portfolio_id=port2.id,
            holdings_value_inr=Decimal("0.0000"),
            cash_balance_inr=Decimal("4000000.0000"),
            total_aum_inr=Decimal("4000000.0000"),
            invested_cost_inr=Decimal("0.0000"),
            unrealized_pnl_inr=Decimal("0.0000"),
        )
    )

    # Seed historical approved + executed order on Portfolio 1 for rich Order Book history
    prop_hist = Proposal(
        proposal_code="PROP-2026-0000",
        portfolio_id=port1.id,
        title="Tranche 1 Core Equity Allocation (Seeded History)",
        current_version_no=1,
        created_by_user_id=pm.id,
    )
    db.add(prop_hist)
    db.flush()
    pl_hist = ProposalLine(
        instrument_id=instruments["DEMO-MF-EQ-001"].id,
        action="BUY",
        target_allocation_pct=Decimal("100.0000"),
        amount_inr=Decimal("1000000.0000"),
        estimated_units=mf_units,
        assumed_price_inr=Decimal("140.0000"),
        price_timestamp=now - timedelta(days=6),
        execution_channel="MUTUAL_FUND_RTA_SIMULATOR",
    )
    pv_hist = ProposalVersion(
        proposal_id=prop_hist.id,
        version_no=1,
        mandate_version_id=mv1.id,
        status="APPROVED",
        rationale="Initial core index allocation.",
        risk_disclosure_snapshot="DEMO DISCLOSURE: Synthetic equity index exposure.",
        total_proposed_amount_inr=Decimal("1000000.0000"),
        snapshot_hash="seed-prop-2026-0000-v1",
        proposed_by_user_id=pm.id,
        submitted_at=now - timedelta(days=6),
        lines=[pl_hist],
    )
    db.add(pv_hist)
    db.flush()
    ci_hist = ClientInstruction(
        client_id=cli1.id,
        portfolio_id=port1.id,
        proposal_version_id=pv_hist.id,
        mandate_version_id=mv1.id,
        investor_user_id=inv1_user.id,
        status="APPROVED",
        confirmation_text="I explicitly approve Tranche 1 Core Equity Allocation (Demo).",
        snapshot_hash=pv_hist.snapshot_hash,
        expires_at=now + timedelta(days=1),
        decided_at=now - timedelta(days=6),
    )
    db.add(ci_hist)
    db.flush()
    ord_hist = Order(
        order_code="ORD-2026-00001",
        client_id=cli1.id,
        portfolio_id=port1.id,
        client_instruction_id=ci_hist.id,
        proposal_line_id=pl_hist.id,
        instrument_id=instruments["DEMO-MF-EQ-001"].id,
        action="BUY",
        execution_channel="MUTUAL_FUND_RTA_SIMULATOR",
        idempotency_key="seed-idem-ord-00001",
        status="EXECUTED",
        ordered_amount_inr=Decimal("1000000.0000"),
        ordered_units=mf_units,
        filled_amount_inr=Decimal("1000000.0000"),
        filled_units=mf_units,
        mock_external_ref="SIM-RTA-SEED001",
        created_by_user_id=ops.id,
    )
    db.add(ord_hist)
    db.flush()
    db.add(
        OrderEvent(
            order_id=ord_hist.id,
            previous_status="CREATED",
            new_status="EXECUTED",
            message="Seeded historical RTA execution.",
            actor_user_id=ops.id,
        )
    )
    db.add(
        Execution(
            order_id=ord_hist.id,
            idempotency_key="seed-idem-exec-00001",
            external_ref="SIM-RTA-SEED001",
            execution_channel="MUTUAL_FUND_RTA_SIMULATOR",
            status="EXECUTED",
            fill_price_inr=Decimal("140.0000"),
            filled_units=mf_units,
            fill_amount_inr=Decimal("1000000.0000"),
            notes="Seeded historical MF RTA fill.",
        )
    )

    # 10. Compliance Alert, Fee Calculation/Ledger, Grievance & Statement
    db.add(
        ComplianceAlert(
            rule_code="MAX_ASSOCIATE_AMC_PCT",
            client_id=cli2.id,
            portfolio_id=port2.id,
            severity="WARNING",
            status="OPEN",
            message="Sample Review: Associate AMC allocation (20.00%) approaching 25% cap; verify Reg 15(1)(c) prior client consent.",
        )
    )
    fc = FeeCalculation(
        client_id=cli1.id,
        portfolio_id=port1.id,
        fee_schedule_id=sched_std.id,
        aum_basis_inr=Decimal("3000000.0000"),
        rate_pct=Decimal("0.7500"),
        period_days=90,
        formula_text="₹3000000.0000 × 0.7500% × (90 / 365) = ₹5547.9452 (Demo)",
        fee_amount_inr=Decimal("5547.9452"),
    )
    db.add(fc)
    db.flush()
    db.add(
        FeeLedgerEntry(
            client_id=cli1.id,
            portfolio_id=port1.id,
            fee_calculation_id=fc.id,
            status="ACCRUED",
            amount_inr=fc.fee_amount_inr,
        )
    )

    grv = Grievance(
        grievance_code="GRV-2026-0001",
        client_id=cli2.id,
        category="STATEMENT_QUERY",
        subject="Clarification on Demo Fee Calculation Basis",
        description="Requesting breakdown of synthetic AUM fee calculation days for Q3 demo period.",
        status="IN_PROGRESS",
        sla_due_at=now + timedelta(days=18),
        created_by_user_id=inv2_user.id,
    )
    db.add(grv)
    db.flush()
    db.add(
        GrievanceEvent(
            grievance_id=grv.id,
            actor_user_id=comp.id,
            status_after="IN_PROGRESS",
            note="Assigned to Compliance Officer; within 21-calendar-day SLA (Reg 16(14)).",
        )
    )

    # Compute monitoring & seed simulated HWM/drawdown alert + review + initial momentum signals
    recompute_portfolio_metrics(db, port1)
    port2.high_water_mark_inr = Decimal("4550000.0000")
    port2.last_value_inr = Decimal("4000000.0000")
    port2.current_drawdown_pct = Decimal("12.0879")
    port2.volatility_30d_pct = Decimal("13.4200")
    port2.benchmark_tracking_error_pct = Decimal("4.1500")
    port2.last_monitored_at = now - timedelta(hours=1)
    db.flush()
    scan_portfolio_alerts(db, port2, recompute=False)

    db.add(
        PortfolioReviewLog(
            portfolio_id=port1.id,
            client_id=cli1.id,
            review_cadence="MONTHLY_INTERNAL",
            period_label="Dec 2026 (Internal)",
            portfolio_return_pct=Decimal("0.7952"),
            drawdown_pct=port1.current_drawdown_pct,
            summary_notes="Core equity & ETF tranche performing within policy; momentum signals healthy; SEBI quarterly client report scheduled.",
            reviewer_user_id=pm.id,
        )
    )
    for ecode in ["DEMO-ETF-EQ-001", "DEMO-ETF-GOLD-001", "DEMO-MF-EQ-001", "DEMO-MF-DEBT-001"]:
        compute_and_persist_instrument_momentum(db, instrument=instruments[ecode], portfolio_id=port1.id)
    for ecode in ["DEMO-ETF-EQ-001", "DEMO-ETF-SENSEX-001", "DEMO-ETF-MOM-001"]:
        compute_and_persist_instrument_momentum(db, instrument=instruments[ecode], portfolio_id=port2.id)

    record_audit_event(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="DEMO_DATA_SEEDED",
        entity_type="System",
        entity_id="seed_demo_data",
        new_state={"clients": 3, "instruments": 9, "portfolios": 2},
        correlation_id="seed-init",
    )
    db.commit()

    # Generate initial statements for Port 1 and Port 2
    generate_portfolio_statement(
        db,
        portfolio_id=port1.id,
        period_label="Q3 FY2026-27 (Demo)",
        actor_user_id=ops.id,
        actor_role="OPERATIONS",
        correlation_id="seed-stmt-1",
    )
    generate_portfolio_statement(
        db,
        portfolio_id=port2.id,
        period_label="Q3 FY2026-27 (Demo)",
        actor_user_id=ops.id,
        actor_role="OPERATIONS",
        correlation_id="seed-stmt-2",
    )
    return {"status": "seeded", "clients": 3, "instruments": 9, "portfolios": 2}


def main() -> None:
    db = SessionLocal()
    try:
        res = seed_all(db)
        print(f"Seed complete: {res}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
