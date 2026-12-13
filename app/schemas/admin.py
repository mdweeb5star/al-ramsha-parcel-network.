import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AdminUserCreate(BaseModel):
    email: str = Field(min_length=6, max_length=320)
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12, max_length=128)
    role_keys: list[str] = Field(min_length=1, max_length=20)
    station_code: str | None = Field(default=None, max_length=40)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("provide a valid email address")
        return normalized


class AdminUserUpdate(BaseModel):
    email: str | None = Field(default=None, min_length=6, max_length=320)
    full_name: str | None = Field(default=None, min_length=1, max_length=160)
    is_active: bool | None = None
    role_keys: list[str] | None = Field(default=None, min_length=1, max_length=20)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("provide a valid email address")
        return normalized

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("full name cannot be blank")
        return normalized


class AdminUserRead(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_active: bool
    station_id: UUID | None
    role_keys: list[str]
    created_at: datetime


class AdminRoleRead(BaseModel):
    id: UUID
    key: str
    name: str
    permission_keys: list[str]


class AdminRolePermissionsUpdate(BaseModel):
    permission_keys: list[str] = Field(max_length=200)


class AdminPermissionRead(BaseModel):
    key: str
    description: str


class AdminAuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    actor_id: UUID
    target_user_id: UUID | None
    action: str
    details: dict
    created_at: datetime
