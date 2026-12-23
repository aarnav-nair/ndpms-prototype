import json
from datetime import UTC, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AppError
from app.models.portfolio import EtfScorecard, EtfUniverseDetail, Instrument, InstrumentPrice
from app.schemas.analytics import EtfDetailUpsertRequest, EtfEvaluationOut
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_decimal


def _quant4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _latest_instrument_price_row(db: Session, instrument: Instrument) -> InstrumentPrice | None:
    return db.scalar(
        select(InstrumentPrice)
        .where(InstrumentPrice.instrument_id == instrument.id)
        .order_by(InstrumentPrice.priced_at.desc())
    )


def evaluate_etf(
    db: Session,
    instrument_id: str,
    *,
    actor_user_id: str | None = None,
    actor_role: str | None = None,
    correlation_id: str = "",
) -> EtfEvaluationOut:
    instrument = db.get(Instrument, instrument_id)
    if not instrument:
        raise AppError("INSTRUMENT_NOT_FOUND", "Instrument not found.", 404)
    detail = db.scalar(
        select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == instrument.id)
    )
    if not detail:
        raise AppError(
            "ETF_DETAIL_NOT_FOUND",
            f"ETF universe due-diligence metadata not configured for {instrument.code}.",
            404,
        )

    min_aum = get_rule_decimal(db, "ETF_MIN_AUM_CR", Decimal("500.0000"))
    min_vol = get_rule_decimal(db, "ETF_MIN_AVG_VOLUME_CR", Decimal("0.5000"))
    max_te = get_rule_decimal(db, "ETF_MAX_TRACKING_ERROR_PCT", Decimal("2.0000"))
    max_spread = get_rule_decimal(db, "ETF_MAX_SPREAD_PCT", Decimal("1.0000"))
    max_conc = get_rule_decimal(db, "ETF_MAX_CONCENTRATION_PCT", Decimal("75.0000"))
    max_prem_disc = get_rule_decimal(db, "ETF_MAX_PREMIUM_DISCOUNT_PCT", Decimal("1.5000"))

    px_row = _latest_instrument_price_row(db, instrument)
    last_price = px_row.nav_or_price_inr if px_row else Decimal("0.0000")
    data_source = px_row.source_label if px_row else "MISSING"
    price_updated_at = px_row.priced_at if px_row else None
    if last_price > 0 and detail.inav_inr > 0:
        prem_disc = _quant4((last_price - detail.inav_inr) / detail.inav_inr * Decimal("100"))
    else:
        prem_disc = Decimal("0.0000")
    detail.premium_discount_pct = prem_disc

    excluded_reasons: list[str] = []
    flags: list[str] = []

    if px_row is None or last_price <= Decimal("0.0000") or detail.inav_inr <= Decimal("0.0000"):
        flags.append("MissingOrZeroPrice")
        excluded_reasons.append("Missing or zero market price / iNAV")
    else:
        if price_updated_at is None:
            flags.append("MissingPriceTimestamp")
            excluded_reasons.append("Missing price timestamp")
        else:
            priced_utc = (
                price_updated_at.replace(tzinfo=UTC)
                if price_updated_at.tzinfo is None
                else price_updated_at.astimezone(UTC)
            )
            if utc_now() - priced_utc > timedelta(days=14):
                flags.append("StalePrice")
                excluded_reasons.append("Stale market price (> 14 days old)")
        if detail.updated_at is not None:
            inav_utc = (
                detail.updated_at.replace(tzinfo=UTC)
                if detail.updated_at.tzinfo is None
                else detail.updated_at.astimezone(UTC)
            )
            if utc_now() - inav_utc > timedelta(days=14):
                flags.append("StaleINAV")
                excluded_reasons.append("Stale iNAV metadata (> 14 days old)")

    if detail.zero_volume_flag or detail.avg_daily_volume_cr <= Decimal("0.0000"):
        flags.append("ZeroVolume")
        excluded_reasons.append("Zero daily trading volume recorded")
    elif detail.avg_daily_volume_cr < min_vol:
        flags.append("LowVolume")
        excluded_reasons.append(
            f"Thin volume ({detail.avg_daily_volume_cr:.2f} Cr/day < {min_vol:.2f} Cr threshold)"
        )

    if detail.aum_cr < min_aum:
        flags.append("LowAUM")
        excluded_reasons.append(f"Small AUM ({detail.aum_cr:.2f} Cr < {min_aum:.2f} Cr threshold)")

    if detail.bid_ask_spread_pct > max_spread:
        flags.append("WideSpread")
        excluded_reasons.append(
            f"Wide bid-ask spread ({detail.bid_ask_spread_pct:.2f}% > {max_spread:.2f}% threshold)"
        )

    if detail.tracking_error_pct > max_te:
        flags.append("HighTrackingError")
        excluded_reasons.append(
            f"High tracking error ({detail.tracking_error_pct:.2f}% > {max_te:.2f}% threshold)"
        )

    if detail.counterparty_risk_flag:
        flags.append("CounterpartyRisk")
        excluded_reasons.append("Synthetic/swap counterparty risk flagged for manual exclusion")

    if abs(prem_disc) > max_prem_disc:
        flags.append("PriceDislocation")
    if detail.top10_concentration_pct > max_conc:
        flags.append("HighConcentration")
    if detail.is_tactical_momentum:
        flags.append("TacticalMomentumSleeve")

    is_excluded = len(excluded_reasons) > 0
    selection_status = "EXCLUDED" if is_excluded else "ELIGIBLE"

    cost_score = _quant4(
        instrument.expense_ratio_pct * Decimal("0.5") + detail.tracking_error_pct * Decimal("0.5")
    )
    aum_denom = max(detail.aum_cr, Decimal("1.0000"))
    vol_denom = max(detail.avg_daily_volume_cr, Decimal("0.0100"))
    liquidity_score = _quant4(
        (Decimal("100.0000") / aum_denom)
        + (Decimal("10.0000") / vol_denom)
        + detail.bid_ask_spread_pct
    )

    if is_excluded:
        composite = Decimal("0.0000")
        rationale = "Excluded: " + "; ".join(excluded_reasons)
    else:
        raw_composite = Decimal("100.0000") - (
            cost_score * Decimal("20") + liquidity_score * Decimal("4")
        )
        composite = _quant4(max(Decimal("10.0000"), min(Decimal("99.0000"), raw_composite)))
        rationale = (
            f"Eligible: {instrument.expense_ratio_pct:.2f}% TER, "
            f"{detail.tracking_error_pct:.2f}% TE, "
            f"₹{detail.aum_cr:.0f} Cr AUM, "
            f"₹{detail.avg_daily_volume_cr:.2f} Cr daily vol, "
            f"{detail.bid_ask_spread_pct:.2f}% spread"
        )

    scorecard = db.scalar(select(EtfScorecard).where(EtfScorecard.instrument_id == instrument.id))
    now = utc_now()
    if not scorecard:
        scorecard = EtfScorecard(
            instrument_id=instrument.id,
            cost_score=cost_score,
            liquidity_score=liquidity_score,
            composite_rank_score=composite,
            is_excluded=is_excluded,
            selection_status=selection_status,
            flags_json=json.dumps(flags),
            excluded_reasons_json=json.dumps(excluded_reasons),
            rationale_summary=rationale,
            evaluated_at=now,
        )
        db.add(scorecard)
    else:
        scorecard.cost_score = cost_score
        scorecard.liquidity_score = liquidity_score
        scorecard.composite_rank_score = composite
        scorecard.is_excluded = is_excluded
        scorecard.selection_status = selection_status
        scorecard.flags_json = json.dumps(flags)
        scorecard.excluded_reasons_json = json.dumps(excluded_reasons)
        scorecard.rationale_summary = rationale
        scorecard.evaluated_at = now

    db.flush()

    if actor_user_id and actor_role:
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="ETF_SCORECARD_EVALUATED",
            entity_type="EtfScorecard",
            entity_id=scorecard.id,
            new_state={
                "instrument_code": instrument.code,
                "selection_status": selection_status,
                "cost_score": str(cost_score),
                "liquidity_score": str(liquidity_score),
                "excluded_reasons": excluded_reasons,
            },
            correlation_id=correlation_id,
        )

    sector_weights = json.loads(detail.sector_weights_json or "{}")
    return EtfEvaluationOut(
        instrument_id=instrument.id,
        code=instrument.code,
        name=instrument.name,
        instrument_type=instrument.instrument_type,
        amc_name=instrument.amc_name,
        isin=detail.isin,
        ticker=detail.ticker,
        asset_class=detail.asset_class,
        primary_index=detail.primary_index,
        provider=detail.provider,
        replication_method=detail.replication_method,
        expense_ratio_pct=instrument.expense_ratio_pct,
        aum_cr=detail.aum_cr,
        avg_daily_volume_cr=detail.avg_daily_volume_cr,
        bid_ask_spread_pct=detail.bid_ask_spread_pct,
        tracking_error_pct=detail.tracking_error_pct,
        tracking_diff_pct=detail.tracking_diff_pct,
        last_price_inr=last_price,
        inav_inr=detail.inav_inr,
        premium_discount_pct=prem_disc,
        top10_concentration_pct=detail.top10_concentration_pct,
        sector_weights=sector_weights,
        counterparty_risk_flag=detail.counterparty_risk_flag,
        zero_volume_flag=detail.zero_volume_flag,
        is_tactical_momentum=detail.is_tactical_momentum,
        cost_score=cost_score,
        liquidity_score=liquidity_score,
        composite_rank_score=composite,
        is_excluded=is_excluded,
        selection_status=selection_status,
        flags=flags,
        excluded_reasons=excluded_reasons,
        rationale_summary=rationale,
        data_source=data_source,
        price_updated_at=price_updated_at,
        evaluated_at=now,
    )


def list_evaluated_etfs(db: Session) -> list[EtfEvaluationOut]:
    details = db.scalars(select(EtfUniverseDetail)).all()
    results: list[EtfEvaluationOut] = []
    for d in details:
        inst = db.get(Instrument, d.instrument_id)
        if not inst or not inst.is_active:
            continue
        sc = db.scalar(select(EtfScorecard).where(EtfScorecard.instrument_id == inst.id))
        if not sc:
            results.append(evaluate_etf(db, inst.id))
            continue
        px_row = _latest_instrument_price_row(db, inst)
        last_price = px_row.nav_or_price_inr if px_row else Decimal("0.0000")
        data_source = px_row.source_label if px_row else "MISSING"
        price_updated_at = px_row.priced_at if px_row else None
        results.append(
            EtfEvaluationOut(
                instrument_id=inst.id,
                code=inst.code,
                name=inst.name,
                instrument_type=inst.instrument_type,
                amc_name=inst.amc_name,
                isin=d.isin,
                ticker=d.ticker,
                asset_class=d.asset_class,
                primary_index=d.primary_index,
                provider=d.provider,
                replication_method=d.replication_method,
                expense_ratio_pct=inst.expense_ratio_pct,
                aum_cr=d.aum_cr,
                avg_daily_volume_cr=d.avg_daily_volume_cr,
                bid_ask_spread_pct=d.bid_ask_spread_pct,
                tracking_error_pct=d.tracking_error_pct,
                tracking_diff_pct=d.tracking_diff_pct,
                last_price_inr=last_price,
                inav_inr=d.inav_inr,
                premium_discount_pct=d.premium_discount_pct,
                top10_concentration_pct=d.top10_concentration_pct,
                sector_weights=json.loads(d.sector_weights_json or "{}"),
                counterparty_risk_flag=d.counterparty_risk_flag,
                zero_volume_flag=d.zero_volume_flag,
                is_tactical_momentum=d.is_tactical_momentum,
                cost_score=sc.cost_score,
                liquidity_score=sc.liquidity_score,
                composite_rank_score=sc.composite_rank_score,
                is_excluded=sc.is_excluded,
                selection_status=sc.selection_status,
                flags=json.loads(sc.flags_json or "[]"),
                excluded_reasons=json.loads(sc.excluded_reasons_json or "[]"),
                rationale_summary=sc.rationale_summary,
                data_source=data_source,
                price_updated_at=price_updated_at,
                evaluated_at=sc.evaluated_at,
            )
        )
    results.sort(key=lambda r: (r.is_excluded, -float(r.composite_rank_score), r.code))
    return results


def upsert_etf_detail(
    db: Session,
    instrument_id: str,
    payload: EtfDetailUpsertRequest,
    *,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> EtfEvaluationOut:
    instrument = db.get(Instrument, instrument_id)
    if not instrument:
        raise AppError("INSTRUMENT_NOT_FOUND", "Instrument not found.", 404)
    dup_isin = db.scalar(
        select(EtfUniverseDetail).where(
            EtfUniverseDetail.isin == payload.isin,
            EtfUniverseDetail.instrument_id != instrument.id,
        )
    )
    if dup_isin:
        raise AppError(
            "DUPLICATE_ISIN", f"ISIN {payload.isin} is already assigned to another instrument.", 409
        )

    detail = db.scalar(
        select(EtfUniverseDetail).where(EtfUniverseDetail.instrument_id == instrument.id)
    )
    if not detail:
        detail = EtfUniverseDetail(
            instrument_id=instrument.id,
            isin=payload.isin,
            ticker=payload.ticker,
            asset_class=payload.asset_class,
            primary_index=payload.primary_index,
            provider=payload.provider,
            replication_method=payload.replication_method,
            aum_cr=payload.aum_cr,
            avg_daily_volume_cr=payload.avg_daily_volume_cr,
            bid_ask_spread_pct=payload.bid_ask_spread_pct,
            tracking_error_pct=payload.tracking_error_pct,
            tracking_diff_pct=payload.tracking_diff_pct,
            inav_inr=payload.inav_inr,
            top10_concentration_pct=payload.top10_concentration_pct,
            sector_weights_json=json.dumps(payload.sector_weights),
            counterparty_risk_flag=payload.counterparty_risk_flag,
            zero_volume_flag=payload.zero_volume_flag,
            is_tactical_momentum=payload.is_tactical_momentum,
        )
        db.add(detail)
    else:
        detail.isin = payload.isin
        detail.ticker = payload.ticker
        detail.asset_class = payload.asset_class
        detail.primary_index = payload.primary_index
        detail.provider = payload.provider
        detail.replication_method = payload.replication_method
        detail.aum_cr = payload.aum_cr
        detail.avg_daily_volume_cr = payload.avg_daily_volume_cr
        detail.bid_ask_spread_pct = payload.bid_ask_spread_pct
        detail.tracking_error_pct = payload.tracking_error_pct
        detail.tracking_diff_pct = payload.tracking_diff_pct
        detail.inav_inr = payload.inav_inr
        detail.top10_concentration_pct = payload.top10_concentration_pct
        detail.sector_weights_json = json.dumps(payload.sector_weights)
        detail.counterparty_risk_flag = payload.counterparty_risk_flag
        detail.zero_volume_flag = payload.zero_volume_flag
        detail.is_tactical_momentum = payload.is_tactical_momentum
    db.flush()

    res = evaluate_etf(
        db,
        instrument.id,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        correlation_id=correlation_id,
    )
    db.commit()
    return res
