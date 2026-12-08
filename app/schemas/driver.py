from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.network import ScheduleRead, StationRead
from app.schemas.parcels import (
    CustomerCreate,
    ParcelDimensionsInput,
    ParcelItemInput,
    ParcelLabelRead,
    ParcelRead,
)


class DeliveryRunCreate(BaseModel):
    station_id: UUID
    driver_id: UUID


class DeliveryRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    station_id: UUID
    driver_id: UUID
    status: str
    version: int
    created_at: datetime
    dispatched_at: datetime | None
    completed_at: datetime | None


class DeliveryRunParcelRead(BaseModel):
    parcel_id: UUID
    tracking_number: str
    status: str
    parcel_version: int
    attempts_used: int = Field(ge=0, le=2)
    attempts_remaining: int = Field(ge=0, le=2)
    recipient_name: str
    recipient_phone: str | None
    recipient_address: str | None
    special_handling_notes: str | None = None
    home_delivery_payer: Literal["merchant", "recipient"] | None = None


class DeliveryRunDetailRead(DeliveryRunRead):
    parcels: list[DeliveryRunParcelRead]


class DeliveryRunAddParcel(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    expected_version: int = Field(ge=1)


class DeliveryRunDispatch(BaseModel):
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class DeliveryAttemptComplete(BaseModel):
    client_event_id: UUID
    expected_parcel_version: int = Field(ge=1)
    outcome: Literal["delivered", "failed"]
    proof_qr: str | None = Field(default=None, min_length=1, max_length=2048)
    home_delivery_payment_method: str | None = Field(
        default=None,
        min_length=2,
        max_length=40,
        description=(
            "Required to record the recipient's 10 LYD door payment when they are the payer."
        ),
    )
    failure_reason: Literal["recipient_unavailable", "other"] | None = None
    notes: str | None = Field(default=None, min_length=1, max_length=1000)

    @model_validator(mode="after")
    def require_outcome_evidence(self):
        if self.outcome == "delivered" and not self.proof_qr:
            raise ValueError("proof_qr is required when outcome is delivered")
        if self.outcome == "failed" and (self.failure_reason is None or not self.notes):
            raise ValueError("failure_reason and notes are required when outcome is failed")
        if self.outcome == "delivered" and (
            self.failure_reason is not None or self.notes is not None
        ):
            raise ValueError("failure fields are not accepted for a delivered outcome")
        return self


class DeliveryActionResult(BaseModel):
    parcel_id: UUID
    attempt_number: int
    attempt_status: str
    parcel_status: str
    parcel_version: int
    home_delivery_fee_amount_dinars: str | None = None
    home_delivery_fee_currency: str | None = None


class ReturnAuthorizationCreate(BaseModel):
    customer_id: UUID
    client_event_id: UUID
    notes: str | None = Field(default=None, max_length=1000)


class ReturnAuthorizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parcel_id: UUID
    customer_id: UUID
    recorded_by: UUID
    client_event_id: UUID
    notes: str | None
    authorized_at: datetime
    dispatched_at: datetime | None


class ReturnDispatch(BaseModel):
    client_event_id: UUID
    expected_parcel_version: int = Field(ge=1)


class DriverHomeRead(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    station: StationRead | None
    schedules: list[ScheduleRead]
    license_number: str | None
    driver_status: str


class DriverShiftStart(BaseModel):
    client_event_id: UUID


class DriverShiftEnd(BaseModel):
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class DriverShiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    driver_id: UUID
    station_id: UUID
    start_client_event_id: UUID
    end_client_event_id: UUID | None
    started_at: datetime
    ended_at: datetime | None
    version: int


class DriverParcelRead(BaseModel):
    id: UUID
    tracking_number: str
    status: str
    version: int
    origin_station_id: UUID
    destination_station_id: UUID


class DriverParcelIntakeCreate(BaseModel):
    client_event_id: UUID
    tracking_number: str | None = Field(default=None, min_length=1, max_length=64)
    destination_station_id: UUID
    sender: CustomerCreate
    recipient: CustomerCreate
    special_handling_notes: str | None = Field(default=None, max_length=1000)
    items: list[ParcelItemInput] = Field(default_factory=list, max_length=50)
    dimensions: ParcelDimensionsInput | None = None


class DriverParcelIntakeRead(BaseModel):
    parcel: ParcelRead
    label: ParcelLabelRead
