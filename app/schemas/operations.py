from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StationSessionCreate(BaseModel):
    schedule_id: UUID
    service_date: date


class StationSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    station_id: UUID
    schedule_id: UUID
    collection_batch_id: UUID | None
    service_date: date
    kind: str
    status: str
    opened_at: datetime
    closed_at: datetime | None


class StationSessionScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class StationSessionScanRead(BaseModel):
    session_id: UUID
    parcel_id: UUID
    tracking_number: str
    action: str
    parcel_status: str
    parcel_version: int


class StationSessionEligibleParcel(BaseModel):
    tracking_number: str
    version: int


class StationSessionEligibleParcelPage(BaseModel):
    items: list[StationSessionEligibleParcel]
    total: int
    offset: int
    limit: int


class RecipientPickupQRScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    qr_payload: str = Field(min_length=32, max_length=200)
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class RecipientPickupQRRead(BaseModel):
    tracking_number: str
    qr_payload: str
    generated_at: datetime
