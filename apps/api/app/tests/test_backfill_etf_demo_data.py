from scripts.backfill_etf_demo_data import backfill_etfs
from sqlalchemy import func, select

from app.models import (
    Client,
    EtfScorecard,
    EtfUniverseDetail,
    Instrument,
    InstrumentPrice,
    Portfolio,
    User,
)


def test_backfill_dry_run_idempotency_partial_data_and_preservation(test_db_session) -> None:
    # 1. Remove newly added ETF scorecards/universe/3 new ETFs to simulate pre-backfill hosted DB
    for sc in test_db_session.scalars(select(EtfScorecard)).all():
        test_db_session.delete(sc)
    for ud in test_db_session.scalars(select(EtfUniverseDetail)).all():
        test_db_session.delete(ud)
    for code in ("DEMO-ETF-SENSEX-001", "DEMO-ETF-MOM-001", "DEMO-ETF-SMALL-001"):
        inst = test_db_session.scalar(select(Instrument).where(Instrument.code == code))
        if inst:
            for px in test_db_session.scalars(
                select(InstrumentPrice).where(InstrumentPrice.instrument_id == inst.id)
            ).all():
                test_db_session.delete(px)
            test_db_session.delete(inst)
    test_db_session.commit()

    users_before = test_db_session.scalar(select(func.count(User.id)))
    clients_before = test_db_session.scalar(select(func.count(Client.id)))
    ports_before = test_db_session.scalar(select(func.count(Portfolio.id)))

    # 2. Dry-run must report planned inserts but leave DB unchanged
    dry = backfill_etfs(test_db_session, dry_run=True)
    assert dry["dry_run"] is True
    assert dry["instruments_added"] == 3
    assert dry["universe_details_added"] == 5
    assert dry["scorecards_evaluated"] == 5
    assert test_db_session.scalar(select(func.count(EtfUniverseDetail.id))) == 0

    # 3. First real execution populates 3 ETFs, 5 universe/scorecards, and 260-day prices
    first = backfill_etfs(test_db_session, dry_run=False)
    assert first["instruments_added"] == 3
    assert first["universe_details_added"] == 5
    assert first["scorecards_evaluated"] == 5
    assert test_db_session.scalar(select(func.count(EtfUniverseDetail.id))) == 5
    assert test_db_session.scalar(select(func.count(EtfScorecard.id))) == 5

    # 4. Second execution is strictly idempotent (zero new inserts)
    second = backfill_etfs(test_db_session, dry_run=False)
    assert second["instruments_added"] == 0
    assert second["universe_details_added"] == 0
    assert second["scorecards_evaluated"] == 0
    assert second["price_bars_added"] == 0

    # 5. Unrelated records are untouched
    assert test_db_session.scalar(select(func.count(User.id))) == users_before
    assert test_db_session.scalar(select(func.count(Client.id))) == clients_before
    assert test_db_session.scalar(select(func.count(Portfolio.id))) == ports_before
