from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_correlation_id, get_user_client, require_roles
from app.core.database import get_db, utc_now
from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.identity import Role, SystemSetting, User, UserRole
from app.models.oversight import ComplianceRule
from app.schemas.auth import (
    CreateUserRequest,
    SystemSettingOut,
    UpdateSettingRequest,
    UpdateUserRolesRequest,
    UserSummary,
)
from app.services.audit_service import record_audit_event

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/users", response_model=list[UserSummary])
def list_users(
    _admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[UserSummary]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    results = []
    for u in users:
        client = get_user_client(db, u)
        results.append(
            UserSummary(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                is_active=u.is_active,
                is_synthetic=u.is_synthetic,
                roles=u.role_names,
                client_id=client.id if client else None,
                created_at=u.created_at,
            )
        )
    return results


@router.post("/users", response_model=UserSummary, status_code=201)
def create_user(
    payload: CreateUserRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> UserSummary:
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise AppError("EMAIL_EXISTS", f"User with email {email} already exists.", 409)

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        is_active=True,
        is_synthetic=True,
    )
    db.add(user)
    db.flush()

    for rname in payload.roles:
        role = db.scalar(select(Role).where(Role.name == rname))
        if not role:
            raise AppError("ROLE_NOT_FOUND", f"Role '{rname}' is invalid.", 422)
        db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit_event(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="USER_CREATED",
        entity_type="User",
        entity_id=user.id,
        new_state={"email": email, "roles": payload.roles},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(user)
    return UserSummary(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_synthetic=user.is_synthetic,
        roles=user.role_names,
        client_id=None,
        created_at=user.created_at,
    )


@router.patch("/users/{user_id}/roles", response_model=UserSummary)
def update_user_roles(
    user_id: str,
    payload: UpdateUserRolesRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> UserSummary:
    user = db.get(User, user_id)
    if not user:
        raise AppError("USER_NOT_FOUND", "User not found.", 404)
    prev_roles = user.role_names

    for ur in list(user.user_roles):
        db.delete(ur)
    db.flush()

    for rname in payload.roles:
        role = db.scalar(select(Role).where(Role.name == rname))
        if not role:
            raise AppError("ROLE_NOT_FOUND", f"Role '{rname}' is invalid.", 422)
        db.add(UserRole(user_id=user.id, role_id=role.id))

    record_audit_event(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="USER_ROLES_UPDATED",
        entity_type="User",
        entity_id=user.id,
        previous_state={"roles": prev_roles},
        new_state={"roles": payload.roles},
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(user)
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


@router.get("/settings", response_model=list[SystemSettingOut])
def list_settings(
    _staff: User = Depends(require_roles("ADMIN", "COMPLIANCE", "OPERATIONS")),
    db: Session = Depends(get_db),
) -> list[SystemSettingOut]:
    rows = db.scalars(select(SystemSetting).order_by(SystemSetting.key)).all()
    return [SystemSettingOut.model_validate(r) for r in rows]


@router.patch("/settings/{key}", response_model=SystemSettingOut)
def update_setting(
    key: str,
    payload: UpdateSettingRequest,
    admin: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    correlation_id: str = Depends(get_correlation_id),
) -> SystemSettingOut:
    setting = db.get(SystemSetting, key)
    if not setting:
        raise AppError("SETTING_NOT_FOUND", f"Setting '{key}' not found.", 404)
    prev = setting.value
    setting.value = payload.value
    setting.updated_by_user_id = admin.id
    setting.updated_at = utc_now()

    if key == "ALLOW_SIF_IN_MVP":
        rule = db.get(ComplianceRule, "ALLOW_SIF_INSTRUMENTS")
        if rule:
            rule.threshold_value = payload.value
            rule.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=admin.id,
        actor_role="ADMIN",
        action="SYSTEM_SETTING_UPDATED",
        entity_type="SystemSetting",
        entity_id=key,
        previous_state=prev,
        new_state=payload.value,
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(setting)
    return SystemSettingOut.model_validate(setting)
