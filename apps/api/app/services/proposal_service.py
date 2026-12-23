import hashlib
import json
from datetime import timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AppError
from app.models.instruction import ClientInstruction, Proposal, ProposalLine, ProposalVersion
from app.models.onboarding import (
    AgreementAcceptance,
    AgreementVersion,
    Client,
    KycCase,
    MandateVersion,
)
from app.models.oversight import NotificationEvent
from app.models.portfolio import Instrument, InstrumentPrice, Portfolio
from app.schemas.instruction import CreateProposalRequest, ProposalLineInput, ReviseProposalRequest
from app.services.audit_service import record_audit_event
from app.services.compliance_service import (
    validate_instruments_and_evaluate_alerts,
    validate_portfolio_exposure_guardrails,
)


def _latest_instrument_price(db: Session, instrument_id: str) -> InstrumentPrice:
    price = db.scalar(
        select(InstrumentPrice)
        .where(InstrumentPrice.instrument_id == instrument_id)
        .order_by(InstrumentPrice.priced_at.desc())
    )
    if not price:
        raise AppError(
            "MISSING_PRICE", f"No synthetic price found for instrument {instrument_id}.", 422
        )
    return price


def _compute_snapshot_hash(
    proposal_id: str,
    version_no: int,
    mandate_version_id: str,
    rationale: str,
    risk_disclosure: str,
    lines: list[ProposalLine],
) -> str:
    payload = {
        "proposal_id": proposal_id,
        "version_no": version_no,
        "mandate_version_id": mandate_version_id,
        "rationale": rationale,
        "risk_disclosure": risk_disclosure,
        "lines": [
            {
                "instrument_id": ln.instrument_id,
                "action": ln.action,
                "amount_inr": str(ln.amount_inr),
                "estimated_units": str(ln.estimated_units),
                "assumed_price_inr": str(ln.assumed_price_inr),
                "channel": ln.execution_channel,
            }
            for ln in lines
        ],
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _build_lines(
    db: Session,
    *,
    client: Client,
    portfolio: Portfolio,
    mandate: MandateVersion,
    line_inputs: list[ProposalLineInput],
) -> tuple[list[ProposalLine], Decimal]:
    if not line_inputs:
        raise AppError(
            "EMPTY_PROPOSAL", "Proposal must include at least one transaction line.", 422
        )

    lines: list[ProposalLine] = []
    compliance_items: list[tuple[Instrument, Decimal, Decimal]] = []
    total_buy_pct = Decimal("0")
    has_buy = any(item.action == "BUY" for item in line_inputs)
    total_amount = Decimal("0")

    for item in line_inputs:
        inst = db.get(Instrument, item.instrument_id)
        if not inst:
            raise AppError(
                "INSTRUMENT_NOT_FOUND", f"Instrument {item.instrument_id} not found.", 404
            )
        price = _latest_instrument_price(db, inst.id)
        if item.action == "BUY" and item.amount_inr < inst.min_order_inr:
            raise AppError(
                "BELOW_MIN_ORDER",
                f"Order amount ₹{item.amount_inr} for {inst.code} is below minimum ₹{inst.min_order_inr}.",
                422,
            )

        if inst.execution_channel == "ETF_EXCHANGE_SIMULATOR":
            est_units = (item.amount_inr / price.nav_or_price_inr).quantize(
                Decimal("1"), rounding=ROUND_DOWN
            )
            est_units = est_units.quantize(Decimal("0.000000"))
            if est_units <= 0:
                raise AppError(
                    "ETF_AMOUNT_TOO_SMALL",
                    f"Amount ₹{item.amount_inr} cannot buy 1 unit of {inst.code} at ₹{price.nav_or_price_inr}.",
                    422,
                )
        else:
            est_units = (
                (item.amount_inr / price.nav_or_price_inr)
                .quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                .quantize(Decimal("0.000000"))
            )

        ln = ProposalLine(
            instrument_id=inst.id,
            action=item.action,
            target_allocation_pct=item.target_allocation_pct.quantize(Decimal("0.0001")),
            amount_inr=item.amount_inr.quantize(Decimal("0.0001")),
            estimated_units=est_units,
            assumed_price_inr=price.nav_or_price_inr.quantize(Decimal("0.0001")),
            price_timestamp=price.priced_at,
            execution_channel=inst.execution_channel,
            currency="INR",
        )
        lines.append(ln)
        compliance_items.append((inst, ln.amount_inr, ln.target_allocation_pct))
        total_amount += ln.amount_inr
        if item.action == "BUY":
            total_buy_pct += ln.target_allocation_pct

    if (
        has_buy
        and total_buy_pct > Decimal("0")
        and abs(total_buy_pct - Decimal("100")) > Decimal("0.01")
    ):
        raise AppError(
            "ALLOCATION_SUM_INVALID",
            f"Target allocation percentages for BUY lines must total 100.00% (got {total_buy_pct}%).",
            422,
        )

    validate_instruments_and_evaluate_alerts(
        db, client=client, portfolio=portfolio, mandate=mandate, line_items=compliance_items
    )
    proposed_exposure_lines = [
        (inst, inp.action, amt)
        for (inst, amt, _pct), inp in zip(compliance_items, line_inputs, strict=True)
    ]
    validate_portfolio_exposure_guardrails(
        db, client=client, portfolio=portfolio, proposed_lines=proposed_exposure_lines
    )
    return lines, total_amount.quantize(Decimal("0.0001"))


def _verify_client_ready_for_submission(db: Session, client: Client) -> MandateVersion:
    kyc = db.scalar(
        select(KycCase).where(KycCase.client_id == client.id).order_by(KycCase.created_at.desc())
    )
    if not kyc or kyc.status != "VERIFIED":
        raise AppError(
            "KYC_NOT_VERIFIED",
            "Client synthetic KYC must be VERIFIED before submitting a proposal.",
            422,
        )

    required_versions = db.scalars(select(AgreementVersion)).all()
    if required_versions:
        accepted_ids = set(
            db.scalars(
                select(AgreementAcceptance.agreement_version_id).where(
                    AgreementAcceptance.client_id == client.id
                )
            ).all()
        )
        required_agreements = {v.agreement_id for v in required_versions}
        accepted_agreements = {v.agreement_id for v in required_versions if v.id in accepted_ids}
        if not required_agreements.issubset(accepted_agreements):
            raise AppError(
                "AGREEMENTS_NOT_ACCEPTED",
                "Client must accept Disclosure Document, MITC, and IMA before proposal submission.",
                422,
            )

    mandate = db.scalar(
        select(MandateVersion)
        .join(MandateVersion.mandate)
        .where(MandateVersion.mandate.has(client_id=client.id), MandateVersion.status == "ACTIVE")
        .order_by(MandateVersion.version_no.desc())
    )
    if not mandate:
        raise AppError("NO_ACTIVE_MANDATE", "Client has no ACTIVE investment mandate version.", 422)
    return mandate


def create_proposal(
    db: Session,
    *,
    payload: CreateProposalRequest,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> Proposal:
    portfolio = db.get(Portfolio, payload.portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    client = db.get(Client, portfolio.client_id)
    mandate = db.get(MandateVersion, portfolio.mandate_version_id)
    if not client or not mandate:
        raise AppError("INVALID_PORTFOLIO_STATE", "Portfolio client or mandate missing.", 422)

    lines, total_amount = _build_lines(
        db, client=client, portfolio=portfolio, mandate=mandate, line_inputs=payload.lines
    )

    existing_count = len(db.scalars(select(Proposal)).all())
    proposal = Proposal(
        proposal_code=f"PROP-2026-{existing_count + 1:04d}",
        portfolio_id=portfolio.id,
        title=payload.title,
        current_version_no=1,
        created_by_user_id=actor_user_id,
    )
    db.add(proposal)
    db.flush()

    version = ProposalVersion(
        proposal_id=proposal.id,
        version_no=1,
        mandate_version_id=mandate.id,
        status="DRAFT",
        is_rebalance=payload.is_rebalance,
        rationale=payload.rationale,
        risk_disclosure_snapshot=payload.risk_disclosure_snapshot,
        fee_impact_snapshot="Configured Demo Rate: 0.75% p.a. (<= 1.00% PR cap), 0% upfront fee.",
        total_proposed_amount_inr=total_amount,
        proposed_by_user_id=actor_user_id,
        lines=lines,
    )
    version.snapshot_hash = _compute_snapshot_hash(
        proposal.id, 1, mandate.id, version.rationale, version.risk_disclosure_snapshot, lines
    )
    db.add(version)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="PROPOSAL_CREATED",
        entity_type="ProposalVersion",
        entity_id=version.id,
        previous_state="",
        new_state={"proposal_code": proposal.proposal_code, "version_no": 1, "status": "DRAFT"},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(proposal)
    return proposal


def revise_proposal(
    db: Session,
    *,
    proposal_id: str,
    payload: ReviseProposalRequest,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> Proposal:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise AppError("PROPOSAL_NOT_FOUND", "Proposal not found.", 404)
    portfolio = db.get(Portfolio, proposal.portfolio_id)
    client = db.get(Client, portfolio.client_id)
    mandate = db.get(MandateVersion, portfolio.mandate_version_id)

    for ver in proposal.versions:
        if ver.status in {"DRAFT", "SUBMITTED", "APPROVED"}:
            prev_status = ver.status
            ver.status = "SUPERSEDED"
            for instr in ver.instructions:
                if instr.status == "APPROVED":
                    instr.status = "REVOKED"
                    instr.revoked_at = utc_now()
            record_audit_event(
                db,
                actor_user_id=actor_user_id,
                actor_role=actor_role,
                action="PROPOSAL_VERSION_SUPERSEDED",
                entity_type="ProposalVersion",
                entity_id=ver.id,
                previous_state=prev_status,
                new_state="SUPERSEDED",
                correlation_id=correlation_id,
            )

    new_vno = proposal.current_version_no + 1
    lines, total_amount = _build_lines(
        db, client=client, portfolio=portfolio, mandate=mandate, line_inputs=payload.lines
    )

    version = ProposalVersion(
        proposal_id=proposal.id,
        version_no=new_vno,
        mandate_version_id=mandate.id,
        status="DRAFT",
        is_rebalance=payload.is_rebalance,
        rationale=payload.rationale,
        risk_disclosure_snapshot=payload.risk_disclosure_snapshot,
        fee_impact_snapshot="Configured Demo Rate: 0.75% p.a. (<= 1.00% PR cap), 0% upfront fee.",
        total_proposed_amount_inr=total_amount,
        proposed_by_user_id=actor_user_id,
        lines=lines,
    )
    version.snapshot_hash = _compute_snapshot_hash(
        proposal.id, new_vno, mandate.id, version.rationale, version.risk_disclosure_snapshot, lines
    )
    proposal.current_version_no = new_vno
    db.add(version)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="PROPOSAL_REVISED",
        entity_type="ProposalVersion",
        entity_id=version.id,
        previous_state={"version_no": new_vno - 1},
        new_state={
            "version_no": new_vno,
            "status": "DRAFT",
            "snapshot_hash": version.snapshot_hash,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(proposal)
    return proposal


def submit_proposal(
    db: Session,
    *,
    proposal_id: str,
    actor_user_id: str,
    actor_role: str,
    correlation_id: str,
) -> ProposalVersion:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise AppError("PROPOSAL_NOT_FOUND", "Proposal not found.", 404)
    version = next(
        (v for v in proposal.versions if v.version_no == proposal.current_version_no), None
    )
    if not version:
        raise AppError("PROPOSAL_VERSION_NOT_FOUND", "Latest proposal version not found.", 404)
    if version.status != "DRAFT":
        raise AppError(
            "INVALID_STATUS_TRANSITION",
            f"Only DRAFT proposals can be submitted (current: {version.status}).",
            409,
        )

    portfolio = db.get(Portfolio, proposal.portfolio_id)
    client = db.get(Client, portfolio.client_id)
    mandate = _verify_client_ready_for_submission(db, client)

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

    version.status = "SUBMITTED"
    version.submitted_at = utc_now()
    version.mandate_version_id = mandate.id
    version.snapshot_hash = _compute_snapshot_hash(
        proposal.id,
        version.version_no,
        mandate.id,
        version.rationale,
        version.risk_disclosure_snapshot,
        version.lines,
    )

    if client.user_id:
        db.add(
            NotificationEvent(
                recipient_user_id=client.user_id,
                title=f"Action Required: Review {proposal.proposal_code} v{version.version_no}",
                body=f"New non-discretionary proposal totaling ₹{version.total_proposed_amount_inr} awaits your explicit decision.",
            )
        )

    record_audit_event(
        db,
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action="PROPOSAL_SUBMITTED",
        entity_type="ProposalVersion",
        entity_id=version.id,
        previous_state="DRAFT",
        new_state={"status": "SUBMITTED", "snapshot_hash": version.snapshot_hash},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(version)
    return version


def record_client_instruction(
    db: Session,
    *,
    proposal_id: str,
    proposal_version_id: str,
    decision: str,
    confirmation_text: str,
    rejection_reason: str,
    investor_user_id: str,
    correlation_id: str,
) -> ClientInstruction:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise AppError("PROPOSAL_NOT_FOUND", "Proposal not found.", 404)
    version = db.get(ProposalVersion, proposal_version_id)
    if not version or version.proposal_id != proposal.id:
        raise AppError("PROPOSAL_VERSION_NOT_FOUND", "Proposal version not found.", 404)

    portfolio = db.get(Portfolio, proposal.portfolio_id)
    client = db.get(Client, portfolio.client_id)
    if not client or client.user_id != investor_user_id:
        raise AppError(
            "FORBIDDEN", "You are not authorized to decide on another investor's proposal.", 403
        )

    existing = db.scalar(
        select(ClientInstruction).where(
            ClientInstruction.proposal_version_id == version.id,
            ClientInstruction.investor_user_id == investor_user_id,
        )
    )
    if existing:
        if existing.status == decision:
            return existing
        raise AppError(
            "INSTRUCTION_ALREADY_RECORDED",
            f"Proposal v{version.version_no} already has instruction decision {existing.status}.",
            409,
        )

    if version.status != "SUBMITTED":
        raise AppError(
            "PROPOSAL_NOT_SUBMITTED",
            f"Proposal version must be SUBMITTED for decision (current: {version.status}).",
            409,
        )

    now = utc_now()
    instruction = ClientInstruction(
        client_id=client.id,
        portfolio_id=portfolio.id,
        proposal_version_id=version.id,
        mandate_version_id=version.mandate_version_id,
        investor_user_id=investor_user_id,
        status=decision,
        confirmation_text=confirmation_text,
        snapshot_hash=version.snapshot_hash,
        rejection_reason=rejection_reason if decision == "REJECTED" else "",
        expires_at=now + timedelta(hours=48),
        decided_at=now,
    )
    db.add(instruction)
    version.status = decision
    db.flush()

    record_audit_event(
        db,
        actor_user_id=investor_user_id,
        actor_role="INVESTOR",
        action=f"CLIENT_INSTRUCTION_{decision}",
        entity_type="ClientInstruction",
        entity_id=instruction.id,
        previous_state="SUBMITTED",
        new_state={
            "status": decision,
            "proposal_version_id": version.id,
            "mandate_version_id": version.mandate_version_id,
            "snapshot_hash": version.snapshot_hash,
        },
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(instruction)
    return instruction


def revoke_client_instruction(
    db: Session,
    *,
    instruction_id: str,
    investor_user_id: str,
    correlation_id: str,
) -> ClientInstruction:
    instr = db.get(ClientInstruction, instruction_id)
    if not instr:
        raise AppError("INSTRUCTION_NOT_FOUND", "Client instruction not found.", 404)
    if instr.investor_user_id != investor_user_id:
        raise AppError("FORBIDDEN", "Cannot revoke another investor's instruction.", 403)
    if instr.orders:
        raise AppError(
            "ORDERS_ALREADY_EXIST", "Cannot revoke instruction after orders have been created.", 409
        )
    if instr.status != "APPROVED":
        raise AppError(
            "INVALID_STATUS",
            f"Only APPROVED instructions can be revoked (current: {instr.status}).",
            409,
        )

    instr.status = "REVOKED"
    instr.revoked_at = utc_now()
    version = db.get(ProposalVersion, instr.proposal_version_id)
    if version:
        version.status = "REVOKED"

    record_audit_event(
        db,
        actor_user_id=investor_user_id,
        actor_role="INVESTOR",
        action="CLIENT_INSTRUCTION_REVOKED",
        entity_type="ClientInstruction",
        entity_id=instr.id,
        previous_state="APPROVED",
        new_state="REVOKED",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(instr)
    return instr
