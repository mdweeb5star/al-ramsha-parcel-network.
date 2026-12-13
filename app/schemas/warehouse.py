from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CollectionBatchCreate(BaseModel):
    station_id: UUID


class CollectionBatchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    station_id: UUID
    status: str
    opened_at: datetime
    closed_at: datetime | None


class CollectionScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class LocalReceiptScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class SortScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID
    expected_version: int = Field(ge=1)
    lane: str | None = Field(default=None, max_length=80)


class ManifestCreate(BaseModel):
    source_station_id: UUID
    destination_station_id: UUID


class ManifestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    source_station_id: UUID
    destination_station_id: UUID
    status: str
    version: int
    created_at: datetime
    dispatched_at: datetime | None
    dispatched_by: UUID | None
    received_at: datetime | None
    received_by: UUID | None


class ManifestAddParcel(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    expected_version: int = Field(ge=1)


class ManifestDispatch(BaseModel):
    client_event_id: UUID
    expected_version: int = Field(ge=1)


class ManifestReceiptScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID
    expected_manifest_version: int = Field(ge=1)
    expected_parcel_version: int = Field(ge=1)
    condition: Literal["normal", "damaged"] = "normal"


class ManifestCloseReceipt(BaseModel):
    expected_version: int = Field(ge=1)


class DispatchContainerCreate(BaseModel):
    source_station_id: UUID
    destination_station_id: UUID
    container_type: Literal["bag", "cage"]


class DispatchContainerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    container_type: str
    source_station_id: UUID
    destination_station_id: UUID
    manifest_id: UUID | None
    status: str
    created_at: datetime
    sealed_at: datetime | None
    sealed_by: UUID | None
    dispatched_at: datetime | None
    dispatched_by: UUID | None
    received_at: datetime | None
    received_by: UUID | None
    parcel_tracking_numbers: list[str] = Field(default_factory=list)


class DispatchContainerScan(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=64)
    client_event_id: UUID


class ContainerAttach(BaseModel):
    expected_manifest_version: int = Field(ge=1)


class ManifestSummary(ManifestRead):
    expected_tracking_numbers: list[str]
    received_tracking_numbers: list[str]
    missing_tracking_numbers: list[str]
    extra_tracking_numbers: list[str]
    damaged_tracking_numbers: list[str]
    variance_ticket_id: UUID | None = None


class ManifestVarianceEscalationRead(BaseModel):
    manifest_id: UUID
    ticket_id: UUID
    status: str
    priority: str
    created_at: datetime


class WarehouseInventoryItem(BaseModel):
    id: UUID
    tracking_number: str
    status: str
    version: int
    station_id: UUID
    station_code: str
    station_name: str
    destination_zone_code: str | None
    destination_zone_name_en: str | None
    destination_zone_name_ar: str | None
    updated_at: datetime


class WarehouseInventoryStatusCount(BaseModel):
    status: str
    count: int


class WarehouseInventoryPage(BaseModel):
    items: list[WarehouseInventoryItem]
    total: int
    offset: int
    limit: int
    status_counts: list[WarehouseInventoryStatusCount]
