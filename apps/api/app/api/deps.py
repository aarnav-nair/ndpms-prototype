import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.models.identity import User
from app.models.onboarding import Client
from app.models.portfolio import Portfolio

bearer_scheme = HTTPBearer(auto_error=False)

STAFF_ROLES = {"ADMIN", "OPERATIONS", "PORTFOLIO_MANAGER", "COMPLIANCE"}


def get_correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", "req-local")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise AppError("UNAUTHORIZED", "Authentication credentials were not provided.", 401)
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise AppError("INVALID_TOKEN", "Invalid or expired authentication token.", 401) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise AppError("INVALID_TOKEN", "Token missing subject claim.", 401)

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AppError("INACTIVE_USER", "User account is inactive or does not exist.", 401)
    return user


def require_roles(*allowed_roles: str):
    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_roles = set(current_user.role_names)
        if not user_roles.intersection(allowed):
            raise AppError(
                "FORBIDDEN",
                f"Role authorization failed. Required one of: {', '.join(sorted(allowed))}.",
                403,
            )
        return current_user

    return _checker


def get_user_client(db: Session, user: User) -> Client | None:
    return db.scalar(select(Client).where(Client.user_id == user.id))


def is_staff(user: User) -> bool:
    return bool(set(user.role_names).intersection(STAFF_ROLES))


def assert_client_access(db: Session, user: User, client_id: str) -> Client:
    client = db.get(Client, client_id)
    if not client:
        raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
    if is_staff(user):
        return client
    if client.user_id != user.id:
        raise AppError(
            "FORBIDDEN", "Access denied: investor cannot access another investor's data.", 403
        )
    return client


def assert_portfolio_access(db: Session, user: User, portfolio_id: str) -> Portfolio:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio:
        raise AppError("PORTFOLIO_NOT_FOUND", "Portfolio not found.", 404)
    assert_client_access(db, user, portfolio.client_id)
    return portfolio
