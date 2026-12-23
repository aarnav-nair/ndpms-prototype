from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import assert_client_access, get_correlation_id, get_current_user, require_roles
from app.core.database import get_db, utc_now
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.execution import CashLedgerEntry
from app.models.identity import Role, User, UserRole
from app.models.onboarding import (
    Agreement,
    AgreementAcceptance,
    AgreementVersion,
    Client,
    ClientContact,
    InvestmentMandate,
    KycCase,
    KycDocument,
    MandateVersion,
    RiskProfile,
)
from app.models.portfolio import Portfolio
from app.schemas.analytics import RiskProfileAssessmentOut, RiskQuestionnaireRequest
from app.schemas.common import PaginatedResponse
from app.schemas.onboarding import (
    AcceptAgreementRequest,
    AgreementVersionOut,
    CashDepositRequest,
    ClientDetailOut,
    ClientOut,
    CreateClientRequest,
    CreateMandateRequest,
    KycCaseOut,
    KycReviewRequest,
    KycSubmitRequest,
    MandateVersionOut,
    RiskProfileOut,
    RiskProfileRequest,
)
from app.schemas.portfolio import CashLedgerEntryOut
from app.services.audit_service import record_audit_event
from app.services.order_service import get_portfolio_cash_balance, record_valuation_snapshot
from app.services.risk_profiling_service import assess_risk_questionnaire, list_risk_profile_history

router = APIRouter(prefix="/clients", tags=["clients"])


def _build_client_detail(db: Session, client: Client) -> ClientDetailOut:
    contact = db.scalar(select(ClientContact).where(ClientContact.client_id == client.id))
    kyc = db.scalar(
        select(KycCase).where(KycCase.client_id == client.id).order_by(KycCase.created_at.desc())
    )
    if kyc:
        _ = kyc.documents
    risk = db.scalar(
        select(RiskProfile)
        .where(RiskProfile.client_id == client.id)
        .order_by(RiskProfile.assessed_at.desc())
    )
    mandate = db.scalar(
        select(MandateVersion)
        .join(MandateVersion.mandate)
        .where(MandateVersion.mandate.has(client_id=client.id), MandateVersion.status == "ACTIVE")
        .order_by(MandateVersion.version_no.desc())
    )
    accepted_count = len(
        db.scalars(
            select(AgreementAcceptance).where(AgreementAcceptance.client_id == client.id)
        ).all()
    )
    required_count = len(db.scalars(select(Agreement)).all()) or 3

    return ClientDetailOut(
        id=client.id,
        client_code=client.client_code,
        user_id=client.user_id,
        full_name=client.full_name,
        client_type=client.client_type,
        synthetic_pan=client.synthetic_pan,
        city=client.city,
        onboarding_status=client.onboarding_status,
        is_accredited_investor=client.is_accredited_investor,
        is_synthetic=client.is_synthetic,
        created_at=client.created_at,
        updated_at=client.updated_at,
        email=contact.email if contact else None,
        phone_masked=contact.phone_masked if contact else None,
        address_line=contact.address_line if contact else None,
        latest_kyc=KycCaseOut.model_validate(kyc) if kyc else None,
        latest_risk_profile=RiskProfileOut.model_validate(risk) if risk else None,
        active_mandate=MandateVersionOut.model_validate(mandate) if mandate else None,
        agreements_accepted_count=accepted_count,
        agreements_required_count=required_count,
    )


@router.get("", response_model=PaginatedResponse[ClientOut])
def list_clients(
    search: str = Query(default=""),
    status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ClientOut]:
    stmt = select(Client).order_by(Client.created_at.desc())
    if "INVESTOR" in current_user.role_names and not any(
        r in current_user.role_names
        for r in ["ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER", "COMPLIANCE"]
    ):
        stmt = stmt.where(Client.user_id == current_user.id)

    all_rows = db.scalars(stmt).all()
    filtered = [
        c
        for c in all_rows
        if (
            not search
            or search.lower() in c.full_name.lower()
            or search.lower() in c.client_code.lower()
        )
        and (not status or c.onboarding_status == status)
    ]
    total = len(filtered)
    paged = filtered[(page - 1) * page_size : page * page_size]
    return PaginatedResponse(
        items=[ClientOut.model_validate(c) for c in paged],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=ClientDetailOut, status_code=201)
def create_client(
    payload: CreateClientRequest,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> ClientDetailOut:
    email = payload.email.lower()
    linked_user_id: str | None = None
    if payload.create_investor_login:
        if db.scalar(select(User).where(User.email == email)):
            raise AppError("EMAIL_EXISTS", f"User email {email} already exists.", 409)
        inv_user = User(
            email=email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.investor_password),
            is_active=True,
            is_synthetic=True,
        )
        db.add(inv_user)
        db.flush()
        inv_role = db.scalar(select(Role).where(Role.name == "INVESTOR"))
        if inv_role:
            db.add(UserRole(user_id=inv_user.id, role_id=inv_role.id))
        linked_user_id = inv_user.id

    existing_count = len(db.scalars(select(Client)).all())
    client = Client(
        client_code=f"DEMO-CLI-{existing_count + 1:04d}",
        user_id=linked_user_id,
        full_name=payload.full_name,
        client_type=payload.client_type,
        synthetic_pan=payload.synthetic_pan.upper(),
        city=payload.city,
        onboarding_status="INVITED",
        is_accredited_investor=payload.is_accredited_investor,
        is_synthetic=True,
    )
    db.add(client)
    db.flush()

    db.add(
        ClientContact(
            client_id=client.id,
            email=email,
            phone_masked=payload.phone_masked,
            address_line=payload.address_line,
            is_primary=True,
        )
    )
    db.add(KycCase(client_id=client.id, status="NOT_STARTED"))

    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="CLIENT_CREATED",
        entity_type="Client",
        entity_id=client.id,
        new_state={"client_code": client.client_code, "onboarding_status": "INVITED"},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(client)
    return _build_client_detail(db, client)


@router.get("/{client_id}", response_model=ClientDetailOut)
def get_client(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ClientDetailOut:
    client = assert_client_access(db, current_user, client_id)
    return _build_client_detail(db, client)


@router.get("/{client_id}/kyc", response_model=KycCaseOut)
def get_kyc(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KycCaseOut:
    assert_client_access(db, current_user, client_id)
    kyc = db.scalar(
        select(KycCase).where(KycCase.client_id == client_id).order_by(KycCase.created_at.desc())
    )
    if not kyc:
        raise AppError("KYC_NOT_FOUND", "KYC case not found.", 404)
    _ = kyc.documents
    return KycCaseOut.model_validate(kyc)


@router.post("/{client_id}/kyc/submit", response_model=KycCaseOut)
def submit_kyc(
    client_id: str,
    payload: KycSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> KycCaseOut:
    client = assert_client_access(db, current_user, client_id)
    kyc = db.scalar(
        select(KycCase).where(KycCase.client_id == client_id).order_by(KycCase.created_at.desc())
    )
    if not kyc:
        kyc = KycCase(client_id=client_id)
        db.add(kyc)
        db.flush()

    prev = kyc.status
    kyc.status = "IN_REVIEW"
    for doc_type, ref in [
        ("SYNTHETIC_PAN", payload.pan_doc_ref),
        ("SYNTHETIC_OVD", payload.ovd_doc_ref),
        ("SYNTHETIC_BANK_PROOF", payload.bank_proof_ref),
        ("SYNTHETIC_DEMAT_CML", payload.demat_cml_ref),
    ]:
        db.add(
            KycDocument(
                kyc_case_id=kyc.id, doc_type=doc_type, synthetic_ref=ref, status="SUBMITTED"
            )
        )

    client.onboarding_status = "KYC_IN_REVIEW"
    client.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        action="KYC_SUBMITTED",
        entity_type="KycCase",
        entity_id=kyc.id,
        previous_state=prev,
        new_state="IN_REVIEW",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(kyc)
    _ = kyc.documents
    return KycCaseOut.model_validate(kyc)


@router.post("/{client_id}/kyc/review", response_model=KycCaseOut)
def review_kyc(
    client_id: str,
    payload: KycReviewRequest,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> KycCaseOut:
    client = db.get(Client, client_id)
    if not client:
        raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
    kyc = db.scalar(
        select(KycCase).where(KycCase.client_id == client_id).order_by(KycCase.created_at.desc())
    )
    if not kyc:
        raise AppError("KYC_NOT_FOUND", "KYC case not found.", 404)

    prev = kyc.status
    kyc.status = payload.decision
    kyc.pan_verified = payload.pan_verified
    kyc.kra_checked = payload.kra_checked
    kyc.aml_screened = payload.aml_screened
    kyc.bank_verified = payload.bank_verified
    kyc.demat_verified = payload.demat_verified
    kyc.reviewer_notes = payload.reviewer_notes
    kyc.reviewed_by_user_id = staff.id
    kyc.reviewed_at = utc_now()

    for doc in kyc.documents:
        doc.status = payload.decision

    client.onboarding_status = "KYC_VERIFIED" if payload.decision == "VERIFIED" else "KYC_REJECTED"
    client.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action=f"KYC_{payload.decision}",
        entity_type="KycCase",
        entity_id=kyc.id,
        previous_state=prev,
        new_state=payload.decision,
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(kyc)
    _ = kyc.documents
    return KycCaseOut.model_validate(kyc)


@router.post("/{client_id}/risk-profile", response_model=RiskProfileOut, status_code=201)
def record_risk_profile(
    client_id: str,
    payload: RiskProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> RiskProfileOut:
    client = assert_client_access(db, current_user, client_id)
    rp = RiskProfile(
        client_id=client.id,
        score=payload.score,
        risk_category=payload.risk_category,
        horizon_years=payload.horizon_years,
        investment_objective=payload.investment_objective,
        liquidity_need=payload.liquidity_need,
        assessed_by_user_id=current_user.id,
    )
    db.add(rp)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        action="RISK_PROFILE_RECORDED",
        entity_type="RiskProfile",
        entity_id=rp.id,
        new_state={"risk_category": rp.risk_category, "score": rp.score},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(rp)
    return RiskProfileOut.model_validate(rp)


@router.get("/{client_id}/agreements", response_model=list[AgreementVersionOut])
def list_client_agreements(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AgreementVersionOut]:
    assert_client_access(db, current_user, client_id)
    versions = db.scalars(select(AgreementVersion).order_by(AgreementVersion.effective_from)).all()
    acceptances = {
        a.agreement_version_id: a
        for a in db.scalars(
            select(AgreementAcceptance).where(AgreementAcceptance.client_id == client_id)
        ).all()
    }
    out = []
    for v in versions:
        acc = acceptances.get(v.id)
        out.append(
            AgreementVersionOut(
                id=v.id,
                agreement_id=v.agreement_id,
                code=v.agreement.code,
                title=v.agreement.title,
                category=v.agreement.category,
                version_no=v.version_no,
                content_markdown=v.content_markdown,
                content_hash=v.content_hash,
                effective_from=v.effective_from,
                accepted=acc is not None,
                accepted_at=acc.accepted_at if acc else None,
            )
        )
    return out


@router.post("/{client_id}/agreements/accept", response_model=AgreementVersionOut)
def accept_agreement(
    client_id: str,
    payload: AcceptAgreementRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> AgreementVersionOut:
    client = assert_client_access(db, current_user, client_id)
    if "INVESTOR" in current_user.role_names and client.user_id != current_user.id:
        raise AppError("FORBIDDEN", "Only the client can accept their own agreement.", 403)
    version = db.get(AgreementVersion, payload.agreement_version_id)
    if not version:
        raise AppError("AGREEMENT_VERSION_NOT_FOUND", "Agreement version not found.", 404)

    existing = db.scalar(
        select(AgreementAcceptance).where(
            AgreementAcceptance.client_id == client.id,
            AgreementAcceptance.agreement_version_id == version.id,
        )
    )
    if not existing:
        existing = AgreementAcceptance(
            client_id=client.id,
            agreement_version_id=version.id,
            accepted_by_user_id=current_user.id,
            consent_text=payload.consent_text,
        )
        db.add(existing)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=current_user.id,
            actor_role=",".join(current_user.role_names),
            action="AGREEMENT_ACCEPTED",
            entity_type="AgreementAcceptance",
            entity_id=existing.id,
            new_state={"agreement_code": version.agreement.code, "version_no": version.version_no},
            correlation_id=correlation_id,
        )

    total_required = len(db.scalars(select(Agreement)).all())
    total_accepted = len(
        db.scalars(
            select(AgreementAcceptance).where(AgreementAcceptance.client_id == client.id)
        ).all()
    )
    if (
        total_required
        and total_accepted >= total_required
        and client.onboarding_status == "KYC_VERIFIED"
    ):
        client.onboarding_status = "ACTIVE"
        client.updated_at = utc_now()

    db.commit()
    db.refresh(existing)
    return AgreementVersionOut(
        id=version.id,
        agreement_id=version.agreement_id,
        code=version.agreement.code,
        title=version.agreement.title,
        category=version.agreement.category,
        version_no=version.version_no,
        content_markdown=version.content_markdown,
        content_hash=version.content_hash,
        effective_from=version.effective_from,
        accepted=True,
        accepted_at=existing.accepted_at,
    )


@router.get("/{client_id}/mandates", response_model=list[MandateVersionOut])
def list_mandates(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MandateVersionOut]:
    assert_client_access(db, current_user, client_id)
    versions = db.scalars(
        select(MandateVersion)
        .join(MandateVersion.mandate)
        .where(MandateVersion.mandate.has(client_id=client_id))
        .order_by(MandateVersion.version_no.desc())
    ).all()
    return [MandateVersionOut.model_validate(v) for v in versions]


@router.post("/{client_id}/mandates", response_model=MandateVersionOut, status_code=201)
def create_mandate_version(
    client_id: str,
    payload: CreateMandateRequest,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> MandateVersionOut:
    client = db.get(Client, client_id)
    if not client:
        raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)

    mandate = db.scalar(select(InvestmentMandate).where(InvestmentMandate.client_id == client.id))
    if not mandate:
        mandate = InvestmentMandate(
            client_id=client.id,
            mandate_code=f"MANDATE-{client.client_code}",
        )
        db.add(mandate)
        db.flush()

    for old in mandate.versions:
        if old.status == "ACTIVE":
            old.status = "SUPERSEDED"

    next_vno = (max((v.version_no for v in mandate.versions), default=0)) + 1
    mv = MandateVersion(
        mandate_id=mandate.id,
        version_no=next_vno,
        approval_mode=payload.approval_mode,
        min_investment_inr=payload.min_investment_inr.quantize(Decimal("0.0001")),
        max_single_instrument_pct=payload.max_single_instrument_pct.quantize(Decimal("0.0001")),
        max_associate_amc_pct=payload.max_associate_amc_pct.quantize(Decimal("0.0001")),
        allowed_channels=payload.allowed_channels,
        allow_sif=False,
        status="ACTIVE",
        accepted_by_investor_at=utc_now(),
    )
    db.add(mv)
    db.flush()

    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="MANDATE_VERSION_CREATED",
        entity_type="MandateVersion",
        entity_id=mv.id,
        new_state={"version_no": next_vno, "min_investment_inr": str(mv.min_investment_inr)},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(mv)
    return MandateVersionOut.model_validate(mv)


@router.post("/{client_id}/cash-deposits", response_model=CashLedgerEntryOut, status_code=201)
def deposit_synthetic_cash(
    client_id: str,
    payload: CashDepositRequest,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> CashLedgerEntryOut:
    client = db.get(Client, client_id)
    if not client:
        raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
    portfolio = db.get(Portfolio, payload.portfolio_id)
    if not portfolio or portfolio.client_id != client.id:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found for client.", 404)

    current_bal = get_portfolio_cash_balance(db, portfolio.id)
    amt = payload.amount_inr.quantize(Decimal("0.0001"))
    entry = CashLedgerEntry(
        client_id=client.id,
        portfolio_id=portfolio.id,
        entry_type="DEPOSIT",
        amount_inr=amt,
        balance_after_inr=(current_bal + amt).quantize(Decimal("0.0001")),
        reference_type="ManualDemoDeposit",
        reference_id=f"DEP-{utc_now().strftime('%Y%m%d%H%M%S')}",
        description=payload.description,
    )
    db.add(entry)
    db.flush()
    record_valuation_snapshot(db, portfolio=portfolio)
    record_audit_event(
        db,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        action="SYNTHETIC_CASH_DEPOSITED",
        entity_type="CashLedgerEntry",
        entity_id=entry.id,
        new_state={"amount_inr": str(amt), "balance_after_inr": str(entry.balance_after_inr)},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(entry)
    return CashLedgerEntryOut.model_validate(entry)


@router.post("/{client_id}/profile", response_model=RiskProfileAssessmentOut, status_code=201)
def submit_risk_questionnaire(
    client_id: str,
    payload: RiskQuestionnaireRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> RiskProfileAssessmentOut:
    client = assert_client_access(db, current_user, client_id)
    return assess_risk_questionnaire(
        db,
        client=client,
        payload=payload,
        actor_user_id=current_user.id,
        actor_role=",".join(current_user.role_names),
        correlation_id=correlation_id,
    )


@router.get("/{client_id}/profile-history", response_model=list[RiskProfileOut])
def get_risk_profile_history(
    client_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RiskProfileOut]:
    assert_client_access(db, current_user, client_id)
    rows = list_risk_profile_history(db, client_id)
    return [RiskProfileOut.model_validate(r) for r in rows]
