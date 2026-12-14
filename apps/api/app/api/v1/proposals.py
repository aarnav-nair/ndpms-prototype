from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    assert_portfolio_access,
    get_correlation_id,
    get_current_user,
    is_staff,
    require_roles,
)
from app.core.database import get_db
from app.core.exceptions import AppError
from app.models.identity import User
from app.models.instruction import ClientInstruction, Proposal, ProposalVersion
from app.models.onboarding import Client
from app.models.portfolio import Portfolio
from app.schemas.instruction import (
    ClientInstructionInput,
    ClientInstructionOut,
    CreateProposalRequest,
    ProposalLineOut,
    ProposalOut,
    ProposalVersionOut,
    ReviseProposalRequest,
)
from app.services import proposal_service

router = APIRouter(tags=["proposals-and-instructions"])


def _to_instruction_out(instr: ClientInstruction) -> ClientInstructionOut:
    return ClientInstructionOut(
        id=instr.id,
        client_id=instr.client_id,
        portfolio_id=instr.portfolio_id,
        proposal_version_id=instr.proposal_version_id,
        mandate_version_id=instr.mandate_version_id,
        investor_user_id=instr.investor_user_id,
        status=instr.status,
        confirmation_text=instr.confirmation_text,
        confirmation_version=instr.confirmation_version,
        snapshot_hash=instr.snapshot_hash,
        rejection_reason=instr.rejection_reason,
        expires_at=instr.expires_at,
        decided_at=instr.decided_at,
        revoked_at=instr.revoked_at,
        has_orders=bool(instr.orders),
    )


def _to_version_out(ver: ProposalVersion) -> ProposalVersionOut:
    instr = ver.instructions[0] if ver.instructions else None
    return ProposalVersionOut(
        id=ver.id,
        proposal_id=ver.proposal_id,
        version_no=ver.version_no,
        mandate_version_id=ver.mandate_version_id,
        status=ver.status,
        is_rebalance=ver.is_rebalance,
        rationale=ver.rationale,
        risk_disclosure_snapshot=ver.risk_disclosure_snapshot,
        fee_impact_snapshot=ver.fee_impact_snapshot,
        total_proposed_amount_inr=ver.total_proposed_amount_inr,
        snapshot_hash=ver.snapshot_hash,
        proposed_by_user_id=ver.proposed_by_user_id,
        submitted_at=ver.submitted_at,
        created_at=ver.created_at,
        lines=[
            ProposalLineOut(
                id=ln.id,
                instrument_id=ln.instrument_id,
                instrument_code=ln.instrument.code if ln.instrument else "",
                instrument_name=ln.instrument.name if ln.instrument else "",
                action=ln.action,
                target_allocation_pct=ln.target_allocation_pct,
                amount_inr=ln.amount_inr,
                estimated_units=ln.estimated_units,
                assumed_price_inr=ln.assumed_price_inr,
                price_timestamp=ln.price_timestamp,
                execution_channel=ln.execution_channel,
                currency=ln.currency,
            )
            for ln in ver.lines
        ],
        instruction=_to_instruction_out(instr) if instr else None,
    )


def _to_proposal_out(p: Proposal) -> ProposalOut:
    versions = [_to_version_out(v) for v in p.versions]
    latest = versions[-1] if versions else None
    return ProposalOut(
        id=p.id,
        proposal_code=p.proposal_code,
        portfolio_id=p.portfolio_id,
        portfolio_name=p.portfolio.name if p.portfolio else "",
        client_id=p.portfolio.client_id if p.portfolio else "",
        client_name=p.portfolio.client.full_name if p.portfolio and p.portfolio.client else "",
        title=p.title,
        current_version_no=p.current_version_no,
        created_at=p.created_at,
        latest_version=latest,
        versions=versions,
    )


@router.get("/proposals", response_model=list[ProposalOut])
def list_proposals(
    portfolio_id: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProposalOut]:
    stmt = select(Proposal).order_by(Proposal.created_at.desc())
    if portfolio_id:
        assert_portfolio_access(db, current_user, portfolio_id)
        stmt = stmt.where(Proposal.portfolio_id == portfolio_id)
    elif not is_staff(current_user):
        client = db.scalar(select(Client).where(Client.user_id == current_user.id))
        if not client:
            return []
        portfolio_ids = db.scalars(
            select(Portfolio.id).where(Portfolio.client_id == client.id)
        ).all()
        if not portfolio_ids:
            return []
        stmt = stmt.where(Proposal.portfolio_id.in_(portfolio_ids))

    rows = db.scalars(stmt).all()
    return [_to_proposal_out(p) for p in rows]


@router.post("/proposals", response_model=ProposalOut, status_code=201)
def create_proposal(
    payload: CreateProposalRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ProposalOut:
    proposal = proposal_service.create_proposal(
        db,
        payload=payload,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    return _to_proposal_out(proposal)


@router.get("/proposals/{proposal_id}", response_model=ProposalOut)
def get_proposal(
    proposal_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProposalOut:
    proposal = db.get(Proposal, proposal_id)
    if not proposal:
        raise AppError("PROPOSAL_NOT_FOUND", "Proposal not found.", 404)
    assert_portfolio_access(db, current_user, proposal.portfolio_id)
    return _to_proposal_out(proposal)


@router.post("/proposals/{proposal_id}/revise", response_model=ProposalOut)
def revise_proposal(
    proposal_id: str,
    payload: ReviseProposalRequest,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ProposalOut:
    proposal = proposal_service.revise_proposal(
        db,
        proposal_id=proposal_id,
        payload=payload,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    return _to_proposal_out(proposal)


@router.post("/proposals/{proposal_id}/submit", response_model=ProposalVersionOut)
def submit_proposal(
    proposal_id: str,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ProposalVersionOut:
    ver = proposal_service.submit_proposal(
        db,
        proposal_id=proposal_id,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    return _to_version_out(ver)


@router.post(
    "/proposals/{proposal_id}/instructions", response_model=ClientInstructionOut, status_code=201
)
def decide_proposal(
    proposal_id: str,
    payload: ClientInstructionInput,
    investor: User = Depends(require_roles("INVESTOR")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ClientInstructionOut:
    instr = proposal_service.record_client_instruction(
        db,
        proposal_id=proposal_id,
        proposal_version_id=payload.proposal_version_id,
        decision=payload.decision,
        confirmation_text=payload.confirmation_text,
        rejection_reason=payload.rejection_reason,
        investor_user_id=investor.id,
        correlation_id=correlation_id,
    )
    return _to_instruction_out(instr)


@router.get("/instructions", response_model=list[ClientInstructionOut])
def list_instructions(
    status: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ClientInstructionOut]:
    stmt = select(ClientInstruction).order_by(ClientInstruction.decided_at.desc())
    if not is_staff(current_user):
        stmt = stmt.where(ClientInstruction.investor_user_id == current_user.id)
    if status:
        stmt = stmt.where(ClientInstruction.status == status)
    rows = db.scalars(stmt).all()
    return [_to_instruction_out(r) for r in rows]


@router.post("/instructions/{instruction_id}/revoke", response_model=ClientInstructionOut)
def revoke_instruction(
    instruction_id: str,
    investor: User = Depends(require_roles("INVESTOR")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ClientInstructionOut:
    instr = proposal_service.revoke_client_instruction(
        db,
        instruction_id=instruction_id,
        investor_user_id=investor.id,
        correlation_id=correlation_id,
    )
    return _to_instruction_out(instr)
