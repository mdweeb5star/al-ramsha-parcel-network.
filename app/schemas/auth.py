from uuid import UUID

from pydantic import BaseModel, ConfigDict


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    station_id: UUID | None
    roles: list[str]
    workspaces: list[str]


class TokenRead(BaseModel):
    access_token: str
    token_type: str = "bearer"
