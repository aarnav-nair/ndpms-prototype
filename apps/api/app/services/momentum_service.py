import json
import math
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AppError
from app.models.execution import Holding
from app.models.oversight import MomentumSignal
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio
from app.schemas.analytics import MomentumScoreComponent, MomentumSignalOut
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_decimal


def _q2(val: float) -> Decimal:
    return Decimal(str(round(val, 2))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: float) -> Decimal:
    return Decimal(str(round(val, 4))).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _ema_series(values: list[float], period: int) -> list[float]:
    if len(values) < period:
        return []
    k = 2.0 / (period + 1)
    sma = sum(values[:period]) / period
    ema = [sma]
    for v in values[period:]:
        ema.append(v * k + ema[-1] * (1.0 - k))
    return ema


def _compute_rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    deltas = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [max(d, 0.0) for d in deltas[:period]]
    losses = [abs(min(d, 0.0)) for d in deltas[:period]]
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    for d in deltas[period:]:
        gain_val = max(d, 0.0)
        loss_val = abs(min(d, 0.0))
        avg_gain = (avg_gain * (period - 1) + gain_val) / period
        avg_loss = (avg_loss * (period - 1) + loss_val) / period
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _compute_adx_close_proxy(closes: list[float], period: int = 14) -> tuple[float, float, float]:
    """Computes directional strength (+DI, -DI, ADX) from daily close series."""
    if len(closes) < period * 2 + 2:
        return 15.0, 20.0, 20.0
    tr_list: list[float] = []
    plus_dm: list[float] = []
    minus_dm: list[float] = []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        tr_list.append(abs(diff) if diff != 0 else closes[i - 1] * 0.001)
        plus_dm.append(diff if diff > 0 else 0.0)
        minus_dm.append(abs(diff) if diff < 0 else 0.0)

    tr_s = sum(tr_list[:period])
    pdm_s = sum(plus_dm[:period])
    mdm_s = sum(minus_dm[:period])
    dx_values: list[float] = []
    last_pdi = 20.0
    last_mdi = 20.0

    for i in range(period, len(tr_list)):
        tr_s = tr_s - (tr_s / period) + tr_list[i]
        pdm_s = pdm_s - (pdm_s / period) + plus_dm[i]
        mdm_s = mdm_s - (mdm_s / period) + minus_dm[i]
        pdi = (pdm_s / tr_s * 100.0) if tr_s > 0 else 0.0
        mdi = (mdm_s / tr_s * 100.0) if tr_s > 0 else 0.0
        denom = pdi + mdi
        dx = (abs(pdi - mdi) / denom * 100.0) if denom > 0 else 0.0
        dx_values.append(dx)
        last_pdi = pdi
        last_mdi = mdi

    if len(dx_values) < period:
        adx = sum(dx_values) / max(len(dx_values), 1)
    else:
        adx = sum(dx_values[:period]) / period
        for dx in dx_values[period:]:
            adx = ((adx * (period - 1)) + dx) / period
    return adx, last_pdi, last_mdi


def compute_momentum_from_prices(
    prices: list[float],
    *,
    threshold_score: int = 50,
) -> dict:
    if len(prices) < 200 or any((not math.isfinite(p) or p <= 0.0) for p in prices):
        return {
            "score": 0,
            "signal": "DATA_UNAVAILABLE",
            "state_label": "Data Unavailable",
            "price": prices[-1] if prices else None,
            "sma_50": None,
            "sma_200": None,
            "macd_line": None,
            "macd_signal": None,
            "macd_hist": None,
            "rsi_14": None,
            "adx_14": None,
            "plus_di_14": None,
            "minus_di_14": None,
            "ret_3m": None,
            "ret_6m": None,
            "ret_12m": None,
            "breakdown": [],
            "rationale": f"Data unavailable: {len(prices)} price bars found (requires >= 200 daily closes for 200-DMA).",
        }

    cur_px = prices[-1]
    sma_50 = sum(prices[-50:]) / 50.0
    sma_200 = sum(prices[-200:]) / 200.0

    ema12 = _ema_series(prices, 12)
    ema26 = _ema_series(prices, 26)
    offset = len(ema12) - len(ema26)
    macd_series = [ema12[offset + i] - ema26[i] for i in range(len(ema26))]
    signal_series = _ema_series(macd_series, 9)
    macd_line = macd_series[-1]
    macd_signal = signal_series[-1] if signal_series else macd_line
    macd_hist = macd_line - macd_signal

    rsi_14 = _compute_rsi(prices, 14)
    adx_14, plus_di, minus_di = _compute_adx_close_proxy(prices, 14)

    def _ret(lookback: int) -> float:
        idx = max(0, len(prices) - 1 - lookback)
        base = prices[idx]
        return ((cur_px / base) - 1.0) * 100.0 if base > 0 else 0.0

    ret_3m = _ret(63)
    ret_6m = _ret(126)
    ret_12m = _ret(min(252, len(prices) - 1))

    breakdown: list[dict] = []
    score = 0

    if cur_px > sma_200:
        pts = 20
        breakdown.append(
            {
                "indicator": "Price vs 200-DMA",
                "value": f"₹{cur_px:.2f} > ₹{sma_200:.2f}",
                "points": pts,
                "note": "Primary uptrend intact above 200-DMA",
            }
        )
    else:
        pts = 0
        breakdown.append(
            {
                "indicator": "Price vs 200-DMA",
                "value": f"₹{cur_px:.2f} < ₹{sma_200:.2f}",
                "points": pts,
                "note": "Bearish regime: price below 200-day moving average",
            }
        )
    score += pts

    if sma_50 > sma_200:
        pts = 15
        breakdown.append(
            {
                "indicator": "50-DMA vs 200-DMA",
                "value": f"{sma_50:.2f} > {sma_200:.2f}",
                "points": pts,
                "note": "Medium-term golden cross structure",
            }
        )
    else:
        pts = 0
        breakdown.append(
            {
                "indicator": "50-DMA vs 200-DMA",
                "value": f"{sma_50:.2f} <= {sma_200:.2f}",
                "points": pts,
                "note": "50-DMA below 200-DMA (weak trend structure)",
            }
        )
    score += pts

    if macd_line > 0 and macd_hist > 0:
        pts = 15
        note = "Positive MACD line and expanding histogram"
    elif macd_line > 0 or macd_hist > 0:
        pts = 8
        note = "Mixed positive MACD impulse"
    else:
        pts = 0
        note = "Negative MACD line and histogram"
    breakdown.append(
        {
            "indicator": "MACD (12/26/9)",
            "value": f"{macd_line:.2f} (hist {macd_hist:+.2f})",
            "points": pts,
            "note": note,
        }
    )
    score += pts

    if adx_14 >= 20 and plus_di > minus_di:
        pts = 15
        note = "Confirmed directional uptrend (ADX >= 20, +DI > -DI)"
    elif plus_di > minus_di:
        pts = 7
        note = "Positive +DI dominance with moderate trend strength"
    else:
        pts = 0
        note = "Selling pressure dominant (-DI >= +DI)"
    breakdown.append(
        {
            "indicator": "ADX / DI (14d)",
            "value": f"ADX {adx_14:.1f} (+DI {plus_di:.1f} / -DI {minus_di:.1f})",
            "points": pts,
            "note": note,
        }
    )
    score += pts

    if ret_6m >= 5.0:
        pts = 15
        note = "Strong 6-month price momentum (>= +5%)"
    elif ret_6m > 0.0:
        pts = 8
        note = "Positive 6-month return"
    else:
        pts = 0
        note = "Negative 6-month return"
    breakdown.append(
        {
            "indicator": "6M Return",
            "value": f"{ret_6m:+.2f}%",
            "points": pts,
            "note": note,
        }
    )
    score += pts

    if ret_12m >= 8.0:
        pts = 10
        note = "Healthy 12-month trend (>= +8%)"
    elif ret_12m > 0.0:
        pts = 5
        note = "Positive 12-month return"
    else:
        pts = 0
        note = "Negative 12-month return"
    breakdown.append(
        {
            "indicator": "12M Return",
            "value": f"{ret_12m:+.2f}%",
            "points": pts,
            "note": note,
        }
    )
    score += pts

    if ret_3m > 0 and 40.0 <= rsi_14 <= 75.0:
        pts = 10
        note = "Constructive 3M trend with healthy RSI band (40-75)"
    elif ret_3m > 0:
        pts = 5
        note = "Positive 3M return"
    else:
        pts = 0
        note = "Weak 3M return / momentum cooling"
    breakdown.append(
        {
            "indicator": "3M Return & RSI(14)",
            "value": f"{ret_3m:+.2f}% | RSI {rsi_14:.1f}",
            "points": pts,
            "note": note,
        }
    )
    score += pts

    score = max(0, min(100, score))

    if cur_px < sma_200 and score < threshold_score:
        signal = "EXIT_RECOMMENDED"
        state_label = "Weak (Exit Recommended)"
        rationale = (
            f"Exit Recommended: Score {score}/100 < {threshold_score} and price (₹{cur_px:.2f}) "
            f"is below 200-DMA (₹{sma_200:.2f}). Manual client approval required to trade."
        )
    elif score < threshold_score:
        signal = "WEAK"
        state_label = "Weak"
        rationale = f"Weak momentum: Score {score}/100 < {threshold_score}. Monitor for breakdown."
    elif cur_px > sma_200 and score >= min(threshold_score + 15, 85):
        signal = "BUY_HOLD"
        state_label = "Strong (Buy/Hold)"
        rationale = (
            f"Strong trend: Score {score}/100 >= {threshold_score}, price above 200-DMA "
            f"(₹{sma_200:.2f}), positive multi-horizon momentum."
        )
    else:
        signal = "HOLD"
        state_label = "Strong (Hold)"
        rationale = f"Hold: Score {score}/100 >= {threshold_score}. Trend remains intact."

    return {
        "score": score,
        "signal": signal,
        "state_label": state_label,
        "price": cur_px,
        "sma_50": sma_50,
        "sma_200": sma_200,
        "macd_line": macd_line,
        "macd_signal": macd_signal,
        "macd_hist": macd_hist,
        "rsi_14": rsi_14,
        "adx_14": adx_14,
        "plus_di_14": plus_di,
        "minus_di_14": minus_di,
        "ret_3m": ret_3m,
        "ret_6m": ret_6m,
        "ret_12m": ret_12m,
        "breakdown": breakdown,
        "rationale": rationale,
    }


def _to_signal_out(
    row: MomentumSignal, inst: Instrument, threshold_score: int
) -> MomentumSignalOut:
    if row.signal == "EXIT_RECOMMENDED":
        state_label = "Weak (Exit Recommended)"
    elif row.signal == "WEAK":
        state_label = "Weak"
    elif row.signal == "BUY_HOLD":
        state_label = "Strong (Buy/Hold)"
    elif row.signal == "HOLD":
        state_label = "Strong (Hold)"
    else:
        state_label = "Data Unavailable"

    raw_breakdown = json.loads(row.breakdown_json or "[]")
    return MomentumSignalOut(
        id=row.id,
        instrument_id=row.instrument_id,
        instrument_code=inst.code,
        instrument_name=inst.name,
        portfolio_id=row.portfolio_id,
        as_of_date=row.as_of_date,
        score=row.score,
        signal=row.signal,
        state_label=state_label,
        price_inr=row.price_inr,
        sma_50=row.sma_50,
        sma_200=row.sma_200,
        macd_line=row.macd_line,
        macd_signal=row.macd_signal,
        macd_hist=row.macd_hist,
        rsi_14=row.rsi_14,
        adx_14=row.adx_14,
        plus_di_14=row.plus_di_14,
        minus_di_14=row.minus_di_14,
        return_3m_pct=row.return_3m_pct,
        return_6m_pct=row.return_6m_pct,
        return_12m_pct=row.return_12m_pct,
        threshold_score=threshold_score,
        breakdown=[MomentumScoreComponent(**c) for c in raw_breakdown],
        rationale=row.rationale,
        computed_at=row.computed_at,
    )


def compute_and_persist_instrument_momentum(
    db: Session,
    *,
    instrument: Instrument,
    portfolio_id: str | None = None,
    as_of: datetime | None = None,
) -> MomentumSignalOut:
    threshold = int(get_rule_decimal(db, "MOMENTUM_EXIT_THRESHOLD_SCORE", Decimal("50")))
    price_rows = db.scalars(
        select(InstrumentPrice)
        .where(InstrumentPrice.instrument_id == instrument.id)
        .order_by(InstrumentPrice.priced_at.asc())
    ).all()
    dedup_by_day: dict = {}
    for r in price_rows:
        dedup_by_day[r.priced_at.date()] = r
    ordered_rows = [dedup_by_day[d] for d in sorted(dedup_by_day.keys())]
    prices = [float(r.nav_or_price_inr) for r in ordered_rows]
    latest_dt = as_of or (ordered_rows[-1].priced_at if ordered_rows else utc_now())
    latest_utc = (
        latest_dt.replace(tzinfo=UTC) if latest_dt.tzinfo is None else latest_dt.astimezone(UTC)
    )

    if ordered_rows and (utc_now() - latest_utc) > timedelta(days=14):
        res = compute_momentum_from_prices([], threshold_score=threshold)
        res["price"] = prices[-1] if prices else None
        res["rationale"] = "Data unavailable: latest market price is stale (> 14 days old)."
    else:
        res = compute_momentum_from_prices(prices, threshold_score=threshold)
    sig = MomentumSignal(
        instrument_id=instrument.id,
        portfolio_id=portfolio_id,
        as_of_date=latest_dt,
        score=res["score"],
        signal=res["signal"],
        price_inr=_q4(res["price"]) if res["price"] is not None else None,
        sma_50=_q4(res["sma_50"]) if res["sma_50"] is not None else None,
        sma_200=_q4(res["sma_200"]) if res["sma_200"] is not None else None,
        macd_line=_q4(res["macd_line"]) if res["macd_line"] is not None else None,
        macd_signal=_q4(res["macd_signal"]) if res["macd_signal"] is not None else None,
        macd_hist=_q4(res["macd_hist"]) if res["macd_hist"] is not None else None,
        rsi_14=_q2(res["rsi_14"]) if res["rsi_14"] is not None else None,
        adx_14=_q2(res["adx_14"]) if res["adx_14"] is not None else None,
        plus_di_14=_q2(res["plus_di_14"]) if res["plus_di_14"] is not None else None,
        minus_di_14=_q2(res["minus_di_14"]) if res["minus_di_14"] is not None else None,
        return_3m_pct=_q4(res["ret_3m"]) if res["ret_3m"] is not None else None,
        return_6m_pct=_q4(res["ret_6m"]) if res["ret_6m"] is not None else None,
        return_12m_pct=_q4(res["ret_12m"]) if res["ret_12m"] is not None else None,
        breakdown_json=json.dumps(res["breakdown"]),
        rationale=res["rationale"],
        computed_at=utc_now(),
    )
    db.add(sig)
    db.flush()
    return _to_signal_out(sig, instrument, threshold)


def _portfolio_instruments(db: Session, portfolio: Portfolio) -> list[Instrument]:
    inst_ids: list[str] = []
    seen: set[str] = set()
    for a in portfolio.allocations:
        if a.instrument_id not in seen:
            inst_ids.append(a.instrument_id)
            seen.add(a.instrument_id)
    holdings = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio.id)).all()
    for h in holdings:
        if h.units > 0 and h.instrument_id not in seen:
            inst_ids.append(h.instrument_id)
            seen.add(h.instrument_id)
    instruments: list[Instrument] = []
    for iid in inst_ids:
        inst = db.get(Instrument, iid)
        if inst:
            instruments.append(inst)
    return instruments


def get_portfolio_momentum(db: Session, portfolio_id: str) -> tuple[int, list[MomentumSignalOut]]:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    threshold = int(get_rule_decimal(db, "MOMENTUM_EXIT_THRESHOLD_SCORE", Decimal("50")))
    instruments = _portfolio_instruments(db, portfolio)
    items: list[MomentumSignalOut] = []
    created_any = False
    for inst in instruments:
        latest = db.scalar(
            select(MomentumSignal)
            .where(
                MomentumSignal.instrument_id == inst.id,
                MomentumSignal.portfolio_id == portfolio.id,
            )
            .order_by(MomentumSignal.computed_at.desc())
        )
        if not latest:
            latest = db.scalar(
                select(MomentumSignal)
                .where(MomentumSignal.instrument_id == inst.id)
                .order_by(MomentumSignal.computed_at.desc())
            )
        if latest:
            items.append(_to_signal_out(latest, inst, threshold))
        else:
            items.append(
                compute_and_persist_instrument_momentum(
                    db, instrument=inst, portfolio_id=portfolio.id
                )
            )
            created_any = True
    if created_any:
        db.commit()
    return threshold, items


def refresh_portfolio_momentum(
    db: Session,
    *,
    portfolio_id: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> tuple[int, list[MomentumSignalOut]]:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    threshold = int(get_rule_decimal(db, "MOMENTUM_EXIT_THRESHOLD_SCORE", Decimal("50")))
    instruments = _portfolio_instruments(db, portfolio)
    items = [
        compute_and_persist_instrument_momentum(db, instrument=inst, portfolio_id=portfolio.id)
        for inst in instruments
    ]
    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="MOMENTUM_SCORES_REFRESHED",
        entity_type="Portfolio",
        entity_id=portfolio.id,
        new_state={
            "portfolio_code": portfolio.portfolio_code,
            "scores": [
                {"code": i.instrument_code, "score": i.score, "signal": i.signal} for i in items
            ],
        },
        correlation_id=correlation_id,
    )
    db.commit()
    return threshold, items


def list_instrument_momentum_history(
    db: Session, instrument_id: str, *, limit: int = 20
) -> list[MomentumSignalOut]:
    inst = db.get(Instrument, instrument_id)
    if not inst:
        raise AppError("INSTRUMENT_NOT_FOUND", "Instrument not found.", 404)
    threshold = int(get_rule_decimal(db, "MOMENTUM_EXIT_THRESHOLD_SCORE", Decimal("50")))
    rows = db.scalars(
        select(MomentumSignal)
        .where(MomentumSignal.instrument_id == instrument_id)
        .order_by(MomentumSignal.computed_at.desc())
        .limit(limit)
    ).all()
    return [_to_signal_out(r, inst, threshold) for r in rows]
