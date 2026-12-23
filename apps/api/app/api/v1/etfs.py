from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_correlation_id, get_current_user, require_roles
from app.core.database import get_db
from app.models.identity import User
from app.schemas.analytics import (
    EtfDetailUpsertRequest,
    EtfEvaluationOut,
    MomentumSignalOut,
)
from app.services.etf_selection_service import evaluate_etf, list_evaluated_etfs, upsert_etf_detail
from app.services.momentum_service import list_instrument_momentum_history

router = APIRouter(prefix="/etfs", tags=["etfs"])


@router.get("", response_model=list[EtfEvaluationOut])
def get_etf_universe(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EtfEvaluationOut]:
    return list_evaluated_etfs(db)


@router.post("/{instrument_id}/evaluate", response_model=EtfEvaluationOut)
def reevaluate_etf(
    instrument_id: str,
    staff: User = Depends(require_roles("ADMIN", "PORTFOLIO_MANAGER", "OPERATIONS", "COMPLIANCE")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> EtfEvaluationOut:
    res = evaluate_etf(
        db,
        instrument_id,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )
    db.commit()
    return res


@router.put("/{instrument_id}/details", response_model=EtfEvaluationOut)
def upsert_etf_metadata(
    instrument_id: str,
    payload: EtfDetailUpsertRequest,
    staff: User = Depends(require_roles("ADMIN", "OPERATIONS")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> EtfEvaluationOut:
    return upsert_etf_detail(
        db,
        instrument_id,
        payload,
        actor_user_id=staff.id,
        actor_role=",".join(staff.role_names),
        correlation_id=correlation_id,
    )


@router.get("/{instrument_id}/momentum/history", response_model=list[MomentumSignalOut])
def get_etf_momentum_history(
    instrument_id: str,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MomentumSignalOut]:
    return list_instrument_momentum_history(db, instrument_id)
