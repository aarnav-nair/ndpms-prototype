from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    assert_client_access,
    get_correlation_id,
    get_current_user,
    is_staff,
    require_roles,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models.execution import Order
from app.models.identity import User
from app.models.onboarding import Client
from app.schemas.instruction import ExecuteOrderRequest, OrderEventOut, OrderOut
from app.services import order_service

router = APIRouter(tags=["orders-and-execution"])


def _to_order_out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        order_code=order.order_code,
        client_id=order.client_id,
        portfolio_id=order.portfolio_id,
        client_instruction_id=order.client_instruction_id,
        proposal_line_id=order.proposal_line_id,
        instrument_id=order.instrument_id,
        instrument_code=order.instrument.code if order.instrument else "",
        instrument_name=order.instrument.name if order.instrument else "",
        action=order.action,
        execution_channel=order.execution_channel,
        status=order.status,
        ordered_amount_inr=order.ordered_amount_inr,
        ordered_units=order.ordered_units,
        filled_amount_inr=order.filled_amount_inr,
        filled_units=order.filled_units,
        mock_external_ref=order.mock_external_ref,
        created_at=order.created_at,
        updated_at=order.updated_at,
        events=[OrderEventOut.model_validate(e) for e in order.events],
        executions=[],
    )


def _to_order_detail_out(order: Order) -> OrderOut:
    out = _to_order_out(order)
    from app.schemas.instruction import ExecutionOut

    out.executions = [ExecutionOut.model_validate(ex) for ex in order.executions]
    return out


@router.post(
    "/instructions/{instruction_id}/convert-orders", response_model=list[OrderOut], status_code=201
)
def convert_orders(
    instruction_id: str,
    idempotency_key: str = Header(alias="Idempotency-Key", default=""),
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> list[OrderOut]:
    orders = order_service.convert_instruction_to_orders(
        db,
        instruction_id=instruction_id,
        idempotency_key=idempotency_key,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    return [_to_order_detail_out(o) for o in orders]


@router.get("/orders", response_model=list[OrderOut])
def list_orders(
    status: str = Query(default=""),
    channel: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    stmt = select(Order).order_by(Order.created_at.desc())
    if not is_staff(current_user):
        client = db.scalar(select(Client).where(Client.user_id == current_user.id))
        if not client:
            return []
        stmt = stmt.where(Order.client_id == client.id)
    if status:
        stmt = stmt.where(Order.status == status)
    if channel:
        stmt = stmt.where(Order.execution_channel == channel)
    rows = db.scalars(stmt).all()
    return [_to_order_detail_out(o) for o in rows]


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    order = db.get(Order, order_id)
    if not order:
        raise AppError("ORDER_NOT_FOUND", "Order not found.", 404)
    assert_client_access(db, current_user, order.client_id)
    return _to_order_detail_out(order)


@router.post("/orders/{order_id}/execute", response_model=OrderOut)
def execute_order(
    order_id: str,
    payload: ExecuteOrderRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", default=""),
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> OrderOut:
    order = order_service.simulate_order_execution(
        db,
        order_id=order_id,
        idempotency_key=idempotency_key,
        outcome=payload.outcome,
        fill_ratio=payload.fill_ratio,
        notes=payload.notes,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    return _to_order_detail_out(order)
