from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_correlation_id, get_current_user, get_user_client
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import create_access_token, login_rate_limiter, verify_password
from app.models.identity import User
from app.schemas.auth import LoginRequest, LoginResponse, UserSummary
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])


def _to_user_summary(db: Session, user: User) -> UserSummary:
    client = get_user_client(db, user)
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_synthetic=user.is_synthetic,
        roles=user.role_names,
        client_id=client.id if client else None,
        created_at=user.created_at,
    )


@router.post("/login", response_model=LoginResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> LoginResponse:
    client_ip = request.client.host if request.client else "local"
    if not login_rate_limiter.check(f"{client_ip}:{payload.email.lower()}"):
        raise AppError("RATE_LIMITED", "Too many login attempts. Please wait a minute.", 429)

    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Invalid email or password.", 401)
    if not user.is_active:
        raise AppError("INACTIVE_USER", "Account is disabled.", 403)

    roles = user.role_names
    token = create_access_token(user.id, roles)
    record_audit_event(
        db,
        actor_user_id=user.id,
        actor_role=",".join(roles) or "USER",
        action="USER_LOGIN",
        entity_type="User",
        entity_id=user.id,
        new_state={"email": user.email},
        correlation_id=correlation_id,
    )
    db.commit()
    return LoginResponse(access_token=token, user=_to_user_summary(db, user))


@router.get("/me", response_model=UserSummary)
def me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserSummary:
    return _to_user_summary(db, current_user)
