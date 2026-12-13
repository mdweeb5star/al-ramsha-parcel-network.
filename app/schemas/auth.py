import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    station_id: UUID | None
    merchant_ids: list[UUID] = Field(default_factory=list)
    roles: list[str]
    workspaces: list[str]


class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PasswordResetRequest(BaseModel):
    identifier: str | None = Field(default=None, min_length=3, max_length=320)
    # Keep the original email-only field compatible with existing clients.
    email: str | None = Field(default=None, min_length=6, max_length=320)

    @model_validator(mode="after")
    def exactly_one_contact_identifier(self):
        values = [
            value.strip()
            for value in (self.identifier, self.email)
            if value and value.strip()
        ]
        if len(values) != 1:
            raise ValueError("provide exactly one email address or phone number")
        if "@" in values[0] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", values[0]):
            raise ValueError("provide a valid email address")
        return self

    @property
    def contact_identifier(self) -> str:
        return (self.identifier or self.email or "").strip()


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class CustomerAccountRegister(BaseModel):
    email: str = Field(min_length=6, max_length=320)
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12, max_length=128)

    @model_validator(mode="after")
    def validate_email(self):
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", self.email.strip()):
            raise ValueError("provide a valid email address")
        return self


class CustomerAccountVerify(BaseModel):
    token: str = Field(min_length=20, max_length=256)


class CustomerAccountMessage(BaseModel):
    message: str = "If an eligible customer record exists, a verification email will be sent."


class CustomerParcelSummary(BaseModel):
    tracking_number: str
    current_status: str
    created_at: datetime
    updated_at: datetime


class CustomerParcelPage(BaseModel):
    items: list[CustomerParcelSummary]
    total: int
    offset: int
    limit: int


class PasswordResetRequestRead(BaseModel):
    message: str = (
        "If an account exists for that email or phone number, "
        "a password reset message will be sent."
    )
