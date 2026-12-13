from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.models.parcel import ParcelStatus


class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=320)
    address_text: str | None = None


class CustomerRead(CustomerCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime


class CustomerShippingQuoteRequest(BaseModel):
    origin_zone_id: UUID
    destination_zone_id: UUID


class CustomerShippingQuoteRead(BaseModel):
    origin_city_code: str
    origin_zone_code: str
    origin_zone_name_en: str
    origin_zone_name_ar: str | None
    destination_city_code: str
    destination_zone_code: str
    destination_zone_name_en: str
    destination_zone_name_ar: str | None
    amount_minor: int
    currency: Literal["LYD"]
    rate_configuration_version: int


class ParcelCreate(BaseModel):
    tracking_number: str | None = Field(default=None, min_length=1, max_length=64)
    merchant_id: UUID | None = None
    destination_zone_id: UUID | None = None
    home_delivery_payer: Literal["merchant", "recipient"] | None = Field(
        default=None,
        description="Set when home delivery is requested; determines who pays the additional fee.",
    )
    special_handling_notes: str | None = Field(default=None, max_length=1000)
    sender_id: UUID
    recipient_id: UUID
    origin_station_id: UUID
    destination_station_id: UUID
    items: list["ParcelItemInput"] = Field(default_factory=list, max_length=50)
    dimensions: "ParcelDimensionsInput | None" = None

    @model_validator(mode="after")
    def validate_home_delivery_payer(self):
        if self.home_delivery_payer == "merchant" and self.merchant_id is None:
            raise ValueError("merchant_payer_requires_merchant")
        return self


class MerchantBulkParcelCreate(BaseModel):
    parcels: list[ParcelCreate] = Field(min_length=1, max_length=100)


class MerchantBulkParcelRead(BaseModel):
    count: int
    parcels: list["ParcelRead"]


class MerchantParcelListItem(BaseModel):
    id: UUID
    tracking_number: str
    canonical_status: str
    version: int
    created_at: datetime


class MerchantParcelListRead(BaseModel):
    items: list[MerchantParcelListItem]
    total: int
    offset: int
    limit: int


class MerchantCustomerPageRead(BaseModel):
    items: list[CustomerRead]
    total: int
    offset: int
    limit: int


class ParcelItemInput(BaseModel):
    description: str = Field(min_length=1, max_length=300)
    quantity: int = Field(default=1, ge=1, le=10000)


class ParcelDimensionsInput(BaseModel):
    length_mm: int | None = Field(default=None, ge=1)
    width_mm: int | None = Field(default=None, ge=1)
    height_mm: int | None = Field(default=None, ge=1)
    weight_g: int | None = Field(default=None, ge=1)


class ParcelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tracking_number: str
    merchant_id: UUID | None
    destination_zone_id: UUID | None
    home_delivery_payer: Literal["merchant", "recipient"] | None
    special_handling_notes: str | None
    sender_id: UUID
    recipient_id: UUID
    origin_station_id: UUID
    destination_station_id: UUID
    status: ParcelStatus
    version: int
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def canonical_status(self) -> str:
        """Expose spec-aligned names while preserving the persisted legacy status."""
        return {
            ParcelStatus.REGISTERED: "BOOKED",
            ParcelStatus.COLLECTED: "COLLECTED",
            ParcelStatus.AT_ORIGIN_STATION: "WAREHOUSE_RECEIVED",
            ParcelStatus.SORTED: "SORTED",
            ParcelStatus.IN_TRANSIT: "DISPATCHED",
            ParcelStatus.AT_DESTINATION_STATION: "AT_DESTINATION_STATION",
            ParcelStatus.READY_FOR_COLLECTION: "READY_FOR_COLLECTION",
            ParcelStatus.COLLECTED_BY_RECIPIENT: "COLLECTED_BY_RECIPIENT",
            ParcelStatus.OUT_FOR_DELIVERY: "OUT_FOR_DELIVERY",
            ParcelStatus.DELIVERED: "DELIVERED",
            ParcelStatus.DELIVERY_FAILED: "DELIVERY_ATTEMPTED",
            ParcelStatus.CANCELLED: "CANCELLED",
            ParcelStatus.RETURN_IN_TRANSIT: "RETURN_IN_TRANSIT",
            ParcelStatus.RETURNED_TO_SENDER: "RETURNED_TO_SENDER",
        }[self.status]


class ParcelLabelRead(BaseModel):
    tracking_number: str
    barcode_value: str
    qr_payload: str
    created_at: datetime


class ParcelEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_event_id: UUID
    parcel_id: UUID
    actor_id: UUID
    station_id: UUID | None
    collection_batch_id: UUID | None
    station_session_id: UUID | None
    manifest_id: UUID | None
    from_status: str | None
    to_status: str
    reason: str | None
    recorded_at: datetime


class PublicTrackingEventRead(BaseModel):
    status: str
    recorded_at: datetime


class PublicTrackingRead(BaseModel):
    tracking_number: str
    current_status: str
    events: list[PublicTrackingEventRead]


class ParcelTransition(BaseModel):
    client_event_id: UUID
    to_status: ParcelStatus
    expected_version: int = Field(ge=1)
    station_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=500)
