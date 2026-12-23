from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AppError
from app.integrations.execution_simulator import simulate_channel_execution
from app.models.execution import (
    CashLedgerEntry,
    Execution,
    Holding,
    Order,
    OrderEvent,
    ValuationSnapshot,
)
from app.models.instruction import ClientInstruction, ProposalVersion
from app.models.onboarding import Client, MandateVersion
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio
from app.services.audit_service import record_audit_event
from app.services.compliance_service import (
    validate_instruments_and_evaluate_alerts,
    validate_portfolio_exposure_guardrails,
)


def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def get_portfolio_cash_balance(db: Session, portfolio_id: str) -> Decimal:
    last_entry = db.scalar(
        select(CashLedgerEntry)
        .where(CashLedgerEntry.portfolio_id == portfolio_id)
        .order_by(CashLedgerEntry.created_at.desc(), CashLedgerEntry.id.desc())
    )
    return last_entry.balance_after_inr if last_entry else Decimal("0.0000")


def record_valuation_snapshot(db: Session, *, portfolio: Portfolio) -> ValuationSnapshot:
    holdings = db.scalars(select(Holding).where(Holding.portfolio_id == portfolio.id)).all()
    holdings_val = Decimal("0.0000")
    invested_cost = Decimal("0.0000")

    for h in holdings:
        if h.units <= 0:
            continue
        latest_price = db.scalar(
            select(InstrumentPrice)
            .where(InstrumentPrice.instrument_id == h.instrument_id)
            .order_by(InstrumentPrice.priced_at.desc())
        )
        px = latest_price.nav_or_price_inr if latest_price else h.avg_cost_inr
        holdings_val += (h.units * px).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        invested_cost += h.invested_cost_inr

    cash_bal = get_portfolio_cash_balance(db, portfolio.id)
    total_aum = (holdings_val + cash_bal).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    unrealized_pnl = (holdings_val - invested_cost).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    snap = ValuationSnapshot(
        client_id=portfolio.client_id,
        portfolio_id=portfolio.id,
        holdings_value_inr=holdings_val,
        cash_balance_inr=cash_bal,
        total_aum_inr=total_aum,
        invested_cost_inr=invested_cost,
        unrealized_pnl_inr=unrealized_pnl,
    )
    db.add(snap)
    from app.services.monitoring_service import recompute_portfolio_metrics

    db.flush()
    recompute_portfolio_metrics(db, portfolio)
    return snap


def convert_instruction_to_orders(
    db: Session,
    *,
    instruction_id: str,
    idempotency_key: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> list[Order]:
    if not idempotency_key.strip():
        raise AppError("MISSING_IDEMPOTENCY_KEY", "Idempotency-Key header is required.", 400)

    existing_by_key = db.scalars(
        select(Order).where(
            Order.client_instruction_id == instruction_id,
            Order.idempotency_key == idempotency_key,
        )
    ).all()
    if existing_by_key:
        return list(existing_by_key)

    instr = db.get(ClientInstruction, instruction_id)
    if not instr:
        raise AppError("INSTRUCTION_NOT_FOUND", "Client instruction not found.", 404)

    if instr.orders:
        raise AppError(
            "INSTRUCTION_ALREADY_CONVERTED",
            "Orders have already been generated for this approved client instruction.",
            409,
        )

    if instr.status != "APPROVED" or instr.revoked_at is not None:
        raise AppError(
            "INSTRUCTION_NOT_APPROVED",
            f"Cannot convert instruction with status '{instr.status}' to orders.",
            422,
        )

    if _as_utc(instr.expires_at) <= utc_now():
        instr.status = "EXPIRED"
        db.commit()
        raise AppError(
            "INSTRUCTION_EXPIRED", "Client instruction has expired; fresh approval required.", 422
        )

    version = db.get(ProposalVersion, instr.proposal_version_id)
    mandate = db.get(MandateVersion, instr.mandate_version_id)
    portfolio = db.get(Portfolio, instr.portfolio_id)
    client = db.get(Client, instr.client_id)

    if not version or version.status != "APPROVED":
        raise AppError(
            "PROPOSAL_VERSION_INVALID",
            "Proposal version is no longer in APPROVED state (may have been revised/superseded).",
            422,
        )
    if version.snapshot_hash != instr.snapshot_hash:
        raise AppError(
            "SNAPSHOT_MISMATCH", "Proposal snapshot hash does not match approved instruction.", 409
        )
    if not mandate or mandate.status != "ACTIVE":
        raise AppError("MANDATE_NOT_ACTIVE", "Approved mandate version is no longer ACTIVE.", 422)

    compliance_items = [
        (db.get(Instrument, ln.instrument_id), ln.amount_inr, ln.target_allocation_pct)
        for ln in version.lines
    ]
    validate_instruments_and_evaluate_alerts(
        db, client=client, portfolio=portfolio, mandate=mandate, line_items=compliance_items
    )
    validate_portfolio_exposure_guardrails(
        db,
        client=client,
        portfolio=portfolio,
        proposed_lines=[
            (db.get(Instrument, ln.instrument_id), ln.action, ln.amount_inr) for ln in version.lines
        ],
        exclude_proposal_version_id=version.id,
    )

    existing_order_count = len(db.scalars(select(Order)).all())
    created_orders: list[Order] = []

    for idx, ln in enumerate(version.lines, start=1):
        order = Order(
            order_code=f"ORD-2026-{existing_order_count + idx:05d}",
            client_id=client.id,
            portfolio_id=portfolio.id,
            client_instruction_id=instr.id,
            proposal_line_id=ln.id,
            instrument_id=ln.instrument_id,
            action=ln.action,
            execution_channel=ln.execution_channel,
            idempotency_key=idempotency_key,
            status="CREATED",
            ordered_amount_inr=ln.amount_inr,
            ordered_units=ln.estimated_units,
            created_by_user_id=actor_user_id,
        )
        db.add(order)
        db.flush()
        db.add(
            OrderEvent(
                order_id=order.id,
                previous_status="NONE",
                new_status="CREATED",
                message=f"Order created from approved instruction {instr.id} (Proposal v{version.version_no}).",
                actor_user_id=actor_user_id,
            )
        )
        created_orders.append(order)

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="INSTRUCTION_CONVERTED_TO_ORDERS",
        entity_type="ClientInstruction",
        entity_id=instr.id,
        previous_state="APPROVED",
        new_state={
            "order_codes": [o.order_code for o in created_orders],
            "idempotency_key": idempotency_key,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    for order in created_orders:
        db.refresh(order)
    return created_orders


def simulate_order_execution(
    db: Session,
    *,
    order_id: str,
    idempotency_key: str,
    outcome: str,
    fill_ratio: Decimal,
    notes: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> Order:
    if not idempotency_key.strip():
        raise AppError("MISSING_IDEMPOTENCY_KEY", "Idempotency-Key header is required.", 400)

    existing_exec = db.scalar(select(Execution).where(Execution.idempotency_key == idempotency_key))
    if existing_exec:
        order = db.get(Order, existing_exec.order_id)
        if order:
            return order

    order = db.get(Order, order_id)
    if not order:
        raise AppError("ORDER_NOT_FOUND", "Order not found.", 404)

    if order.status in {"EXECUTED", "PARTIALLY_EXECUTED", "FAILED", "CANCELLED"}:
        raise AppError(
            "ORDER_ALREADY_TERMINAL",
            f"Order {order.order_code} is already in terminal/settled state '{order.status}'.",
            409,
        )

    instr = db.get(ClientInstruction, order.client_instruction_id)
    if not instr or instr.status != "APPROVED":
        raise AppError(
            "INSTRUCTION_NOT_APPROVED", "Underlying client instruction is not APPROVED.", 422
        )

    inst = db.get(Instrument, order.instrument_id)
    portfolio = db.get(Portfolio, order.portfolio_id)
    latest_price = db.scalar(
        select(InstrumentPrice)
        .where(InstrumentPrice.instrument_id == inst.id)
        .order_by(InstrumentPrice.priced_at.desc())
    )
    ref_price = (
        latest_price.nav_or_price_inr
        if latest_price
        else (order.ordered_amount_inr / order.ordered_units)
    )

    sim = simulate_channel_execution(
        execution_channel=order.execution_channel,
        action=order.action,
        ordered_amount_inr=order.ordered_amount_inr,
        ordered_units=order.ordered_units,
        reference_price_inr=ref_price,
        lot_size=inst.lot_size,
        outcome=outcome,
        fill_ratio=fill_ratio,
    )

    prev_status = order.status

    if sim.status in {"EXECUTED", "PARTIALLY_EXECUTED"} and sim.filled_units > 0:
        cash_bal = get_portfolio_cash_balance(db, portfolio.id)
        holding = db.scalar(
            select(Holding).where(
                Holding.portfolio_id == portfolio.id, Holding.instrument_id == inst.id
            )
        )

        if order.action == "BUY":
            if cash_bal < sim.fill_amount_inr:
                raise AppError(
                    "INSUFFICIENT_CLIENT_CASH",
                    f"Segregated portfolio cash balance ₹{cash_bal} is less than fill amount ₹{sim.fill_amount_inr}.",
                    422,
                )
            new_cash = (cash_bal - sim.fill_amount_inr).quantize(Decimal("0.0001"))
            db.add(
                CashLedgerEntry(
                    client_id=order.client_id,
                    portfolio_id=portfolio.id,
                    entry_type="ORDER_DEBIT",
                    amount_inr=-sim.fill_amount_inr,
                    balance_after_inr=new_cash,
                    reference_type="Order",
                    reference_id=order.order_code,
                    description=f"Simulated BUY settlement for {inst.code} ({sim.external_ref})",
                )
            )
            if not holding:
                holding = Holding(
                    client_id=order.client_id,
                    portfolio_id=portfolio.id,
                    instrument_id=inst.id,
                    units=sim.filled_units,
                    avg_cost_inr=sim.fill_price_inr,
                    invested_cost_inr=sim.fill_amount_inr,
                )
                db.add(holding)
            else:
                new_units = (holding.units + sim.filled_units).quantize(Decimal("0.000000"))
                new_cost = (holding.invested_cost_inr + sim.fill_amount_inr).quantize(
                    Decimal("0.0001")
                )
                holding.units = new_units
                holding.invested_cost_inr = new_cost
                holding.avg_cost_inr = (new_cost / new_units).quantize(
                    Decimal("0.0001"), rounding=ROUND_HALF_UP
                )
                holding.updated_at = utc_now()
        else:  # SELL
            if not holding or holding.units < sim.filled_units:
                avail = holding.units if holding else Decimal("0")
                raise AppError(
                    "INSUFFICIENT_HOLDING_UNITS",
                    f"Holding units ({avail}) insufficient to sell {sim.filled_units} units of {inst.code}.",
                    422,
                )
            proportion_sold = sim.filled_units / holding.units
            cost_reduced = (holding.invested_cost_inr * proportion_sold).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            holding.units = (holding.units - sim.filled_units).quantize(Decimal("0.000000"))
            holding.invested_cost_inr = max(
                Decimal("0.0000"), holding.invested_cost_inr - cost_reduced
            )
            if holding.units == 0:
                holding.avg_cost_inr = Decimal("0.0000")
            holding.updated_at = utc_now()

            new_cash = (cash_bal + sim.fill_amount_inr).quantize(Decimal("0.0001"))
            db.add(
                CashLedgerEntry(
                    client_id=order.client_id,
                    portfolio_id=portfolio.id,
                    entry_type="ORDER_CREDIT",
                    amount_inr=sim.fill_amount_inr,
                    balance_after_inr=new_cash,
                    reference_type="Order",
                    reference_id=order.order_code,
                    description=f"Simulated SELL settlement for {inst.code} ({sim.external_ref})",
                )
            )

    execution = Execution(
        order_id=order.id,
        idempotency_key=idempotency_key,
        external_ref=sim.external_ref,
        execution_channel=order.execution_channel,
        status=sim.status,
        fill_price_inr=sim.fill_price_inr,
        filled_units=sim.filled_units,
        fill_amount_inr=sim.fill_amount_inr,
        notes=notes or sim.notes,
    )
    db.add(execution)

    order.status = sim.status
    order.filled_units = sim.filled_units
    order.filled_amount_inr = sim.fill_amount_inr
    order.mock_external_ref = sim.external_ref
    order.updated_at = utc_now()

    db.add(
        OrderEvent(
            order_id=order.id,
            previous_status=prev_status,
            new_status=sim.status,
            message=notes or sim.notes,
            actor_user_id=actor_user_id,
        )
    )

    if sim.status in {"EXECUTED", "PARTIALLY_EXECUTED"}:
        db.flush()
        record_valuation_snapshot(db, portfolio=portfolio)

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=f"ORDER_{sim.status}",
        entity_type="Order",
        entity_id=order.id,
        previous_state=prev_status,
        new_state={
            "status": sim.status,
            "external_ref": sim.external_ref,
            "filled_units": str(sim.filled_units),
            "fill_amount_inr": str(sim.fill_amount_inr),
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(order)
    return order
