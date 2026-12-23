from fastapi.testclient import TestClient

from app.services.momentum_service import compute_momentum_from_prices
from app.tests.conftest import auth_headers


def test_momentum_math_uptrend_downtrend_and_data_unavailable() -> None:
    # 1. Insufficient history -> DATA_UNAVAILABLE
    short_res = compute_momentum_from_prices([100.0 + i for i in range(50)], threshold_score=50)
    assert short_res["signal"] == "DATA_UNAVAILABLE"
    assert short_res["score"] == 0

    # 2. Strong 260-day uptrend -> score >= 50 (BUY_HOLD or HOLD)
    uptrend = [100.0 * (1.0 + 0.0018 * i) for i in range(260)]
    up_res = compute_momentum_from_prices(uptrend, threshold_score=50)
    assert up_res["score"] >= 50
    assert up_res["signal"] in {"BUY_HOLD", "HOLD"}
    assert up_res["sma_50"] is not None and up_res["sma_200"] is not None
    assert up_res["sma_50"] > up_res["sma_200"]

    # 3. Sharp breakdown below 200-DMA -> EXIT_RECOMMENDED (< 50)
    downtrend = [100.0 + 0.25 * i for i in range(190)] + [147.0 - 0.85 * i for i in range(70)]
    down_res = compute_momentum_from_prices(downtrend, threshold_score=50)
    assert down_res["score"] < 50
    assert down_res["signal"] == "EXIT_RECOMMENDED"


def test_portfolio_momentum_api_refresh_and_history(client: TestClient) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    priya_headers = auth_headers(client, "priya.nair@demo-investor.local")

    portfolios = client.get("/api/v1/portfolios", headers=pm_headers).json()
    port2 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0002")

    # 1. Get initial momentum
    mom_resp = client.get(f"/api/v1/portfolios/{port2['id']}/momentum", headers=priya_headers)
    assert mom_resp.status_code == 200, mom_resp.text
    items = mom_resp.json()["items"]
    assert len(items) >= 2
    assert all(0 <= i["score"] <= 100 for i in items)

    # 2. Refresh momentum & verify history appended
    ref_resp = client.post(
        f"/api/v1/portfolios/{port2['id']}/momentum/refresh", headers=priya_headers
    )
    assert ref_resp.status_code == 200, ref_resp.text
    ref_items = ref_resp.json()["items"]
    first_inst_id = ref_items[0]["instrument_id"]

    hist_resp = client.get(f"/api/v1/etfs/{first_inst_id}/momentum/history", headers=pm_headers)
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 2


def test_momentum_zero_flat_and_exact_sma_math() -> None:
    # Zero/negative price -> DATA_UNAVAILABLE
    zero_res = compute_momentum_from_prices([100.0] * 199 + [0.0], threshold_score=50)
    assert zero_res["signal"] == "DATA_UNAVAILABLE"

    # Flat price series -> RSI 50, ADX 0/low, score < 50 (no division-by-zero)
    flat_res = compute_momentum_from_prices([100.0] * 260, threshold_score=50)
    assert flat_res["signal"] in {"WEAK", "EXIT_RECOMMENDED"}
    assert flat_res["sma_50"] == 100.0
    assert flat_res["sma_200"] == 100.0

    # Independent SMA check on known linear series 1..260
    lin = [float(i) for i in range(1, 261)]
    lin_res = compute_momentum_from_prices(lin, threshold_score=50)
    assert abs(lin_res["sma_50"] - sum(lin[-50:]) / 50.0) < 1e-6
    assert abs(lin_res["sma_200"] - sum(lin[-200:]) / 200.0) < 1e-6


def test_momentum_stale_price_returns_data_unavailable(client: TestClient, test_db_session) -> None:
    from datetime import timedelta

    from sqlalchemy import select

    from app.core.database import utc_now
    from app.models.portfolio import Instrument, InstrumentPrice
    from app.services.momentum_service import compute_and_persist_instrument_momentum

    inst = test_db_session.scalar(select(Instrument).where(Instrument.code == "DEMO-ETF-EQ-001"))
    prices = test_db_session.scalars(
        select(InstrumentPrice).where(InstrumentPrice.instrument_id == inst.id)
    ).all()
    for px in prices:
        px.priced_at = utc_now() - timedelta(days=20 + prices.index(px))
    test_db_session.commit()

    out = compute_and_persist_instrument_momentum(test_db_session, instrument=inst)
    assert out.signal == "DATA_UNAVAILABLE"
    assert "stale" in out.rationale.lower()
