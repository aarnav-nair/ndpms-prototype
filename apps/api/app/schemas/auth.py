from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.schemas.common import ORMModel

DemoEmail = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class LoginRequest(BaseModel):
    email: DemoEmail
    password: str = Field(min_length=6, max_length=128)


class UserSummary(ORMModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    is_synthetic: bool
    roles: list[str]
    client_id: str | None = None
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary


class CreateUserRequest(BaseModel):
    email: DemoEmail
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    roles: list[str] = Field(min_length=1)


class UpdateUserRolesRequest(BaseModel):
    roles: list[str] = Field(min_length=1)


class SystemSettingOut(ORMModel):
    key: str
    value: str
    description: str
    updated_at: datetime


class UpdateSettingRequest(BaseModel):
    value: str = Field(min_length=1, max_length=500)
