import uuid
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class SimulatedFillResult:
    external_ref: str
    status: str
    fill_price_inr: Decimal
    filled_units: Decimal
    fill_amount_inr: Decimal
    notes: str


def simulate_channel_execution(
    *,
    execution_channel: str,
    action: str,
    ordered_amount_inr: Decimal,
    ordered_units: Decimal,
    reference_price_inr: Decimal,
    lot_size: int,
    outcome: str,
    fill_ratio: Decimal,
) -> SimulatedFillResult:
    """Simulate RTA (NAV fractional) or Exchange (integer lot) execution deterministically."""
    prefix = "SIM-RTA" if execution_channel == "MUTUAL_FUND_RTA_SIMULATOR" else "SIM-EXCH"
    external_ref = f"{prefix}-{uuid.uuid4().hex[:10].upper()}"

    if outcome in {"FAILED", "CANCELLED"}:
        return SimulatedFillResult(
            external_ref=external_ref,
            status=outcome,
            fill_price_inr=reference_price_inr.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            filled_units=Decimal("0.000000"),
            fill_amount_inr=Decimal("0.0000"),
            notes=f"Simulated {outcome.lower()} on {execution_channel}; zero holdings/cash impact.",
        )

    effective_ratio = Decimal("1.0") if outcome == "EXECUTED" else fill_ratio
    target_amount = (ordered_amount_inr * effective_ratio).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )

    if execution_channel == "ETF_EXCHANGE_SIMULATOR":
        lot = Decimal(max(1, lot_size))
        raw_lots = (target_amount / (reference_price_inr * lot)).quantize(
            Decimal("1"), rounding=ROUND_DOWN
        )
        filled_units = (raw_lots * lot).quantize(Decimal("0.000000"))
        if filled_units <= 0 and ordered_units >= lot:
            filled_units = lot.quantize(Decimal("0.000000"))
        fill_amount_inr = (filled_units * reference_price_inr).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        notes = f"Simulated Exchange ETF fill ({int(filled_units)} integer units @ ₹{reference_price_inr})."
    else:
        filled_units = (target_amount / reference_price_inr).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        filled_units = filled_units.quantize(Decimal("0.000000"))
        fill_amount_inr = (filled_units * reference_price_inr).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        notes = f"Simulated Direct MF RTA NAV allotment ({filled_units} units @ NAV ₹{reference_price_inr})."

    return SimulatedFillResult(
        external_ref=external_ref,
        status=outcome,
        fill_price_inr=reference_price_inr.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
        filled_units=filled_units,
        fill_amount_inr=fill_amount_inr,
        notes=notes,
    )
