from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_correlation_id, get_current_user, require_roles
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models.identity import User
from app.models.portfolio import Instrument, InstrumentPrice
from app.schemas.portfolio import (
    CreateInstrumentRequest,
    InstrumentOut,
    UpdateInstrumentPriceRequest,
)
from app.services.audit_service import record_audit_event
from app.services.compliance_service import get_rule_bool

router = APIRouter(prefix="/instruments", tags=["instruments"])


def _to_instrument_out(inst: Instrument) -> InstrumentOut:
    latest = inst.prices[0] if inst.prices else None
    return InstrumentOut(
        id=inst.id,
        code=inst.code,
        name=inst.name,
        instrument_type=inst.instrument_type,
        product_category=inst.product_category,
        amc_name=inst.amc_name,
        plan_type=inst.plan_type,
        is_direct_plan=inst.is_direct_plan,
        is_associate_amc=inst.is_associate_amc,
        is_sif=inst.is_sif,
        execution_channel=inst.execution_channel,
        risk_label=inst.risk_label,
        min_order_inr=inst.min_order_inr,
        lot_size=inst.lot_size,
        expense_ratio_pct=inst.expense_ratio_pct,
        is_active=inst.is_active,
        is_synthetic=inst.is_synthetic,
        latest_price_inr=latest.nav_or_price_inr if latest else None,
        latest_priced_at=latest.priced_at if latest else None,
        etf_selection_status=inst.etf_scorecard.selection_status if inst.etf_scorecard else None,
        etf_is_excluded=inst.etf_scorecard.is_excluded if inst.etf_scorecard else None,
        etf_rationale=inst.etf_scorecard.rationale_summary if inst.etf_scorecard else None,
    )


@router.get("", response_model=list[InstrumentOut])
def list_instruments(
    channel: str = Query(default=""),
    include_sif: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[InstrumentOut]:
    allow_sif = get_rule_bool(db, "ALLOW_SIF_INSTRUMENTS", False)
    rows = db.scalars(select(Instrument).order_by(Instrument.code)).all()
    out = []
    for inst in rows:
        if inst.is_sif and not (include_sif and allow_sif):
            continue
        if channel and inst.execution_channel != channel:
            continue
        out.append(_to_instrument_out(inst))
    return out


@router.post("", response_model=InstrumentOut, status_code=201)
def create_instrument(
    payload: CreateInstrumentRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> InstrumentOut:
    if db.scalar(select(Instrument).where(Instrument.code == payload.code)):
        raise AppError("INSTRUMENT_EXISTS", f"Instrument {payload.code} already exists.", 409)
    if payload.instrument_type in {"MF_DIRECT", "INDEX_FUND_DIRECT"} and not payload.is_direct_plan:
        raise AppError(
            "NON_DIRECT_PLAN_DISALLOWED",
            "Only Direct Mutual Fund plans are permitted under PRIM.",
            422,
        )

    inst = Instrument(
        code=payload.code,
        name=payload.name,
        instrument_type=payload.instrument_type,
        product_category=payload.product_category,
        amc_name=payload.amc_name,
        plan_type="DIRECT" if payload.is_direct_plan else "EXCHANGE",
        is_direct_plan=payload.is_direct_plan,
        is_associate_amc=payload.is_associate_amc,
        is_sif=payload.is_sif or payload.instrument_type == "SIF",
        execution_channel=payload.execution_channel,
        risk_label=payload.risk_label,
        min_order_inr=payload.min_order_inr.quantize(Decimal("0.0001")),
        lot_size=payload.lot_size,
        expense_ratio_pct=payload.expense_ratio_pct.quantize(Decimal("0.0001")),
        is_active=True,
        is_synthetic=True,
    )
    db.add(inst)
    db.flush()

    db.add(
        InstrumentPrice(
            instrument_id=inst.id,
            nav_or_price_inr=payload.initial_price_inr.quantize(Decimal("0.0001")),
            source_label="SYNTHETIC_DEMO_INITIAL",
        )
    )
    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="INSTRUMENT_CREATED",
        entity_type="Instrument",
        entity_id=inst.id,
        new_state={"code": inst.code, "channel": inst.execution_channel},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(inst)
    return _to_instrument_out(inst)


@router.patch("/{instrument_id}/price", response_model=InstrumentOut)
def update_instrument_price(
    instrument_id: str,
    payload: UpdateInstrumentPriceRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> InstrumentOut:
    inst = db.get(Instrument, instrument_id)
    if not inst:
        raise AppError("INSTRUMENT_NOT_FOUND", "Instrument not found.", 404)
    prev = str(inst.prices[0].nav_or_price_inr) if inst.prices else "NONE"
    px = InstrumentPrice(
        instrument_id=inst.id,
        nav_or_price_inr=payload.nav_or_price_inr.quantize(Decimal("0.0001")),
        source_label=payload.source_label,
    )
    db.add(px)
    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="SYNTHETIC_PRICE_UPDATED",
        entity_type="Instrument",
        entity_id=inst.id,
        previous_state=prev,
        new_state=str(px.nav_or_price_inr),
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(inst)
    return _to_instrument_out(inst)
