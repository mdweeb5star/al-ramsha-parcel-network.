from datetime import date, time
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CityCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name_en: str = Field(min_length=1, max_length=120)
    name_ar: str | None = Field(default=None, max_length=120)


class CityRead(CityCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    is_active: bool


class ZoneCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name_en: str = Field(min_length=1, max_length=120)
    name_ar: str | None = Field(default=None, max_length=120)


class ZoneRead(ZoneCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    city_id: UUID
    is_active: bool


class StationCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=160)
    zone_id: UUID
    address_text: str | None = Field(default=None, max_length=500)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    parcel_capacity: int | None = Field(default=None, ge=1)


class StationRead(BaseModel):
    id: UUID
    code: str
    name: str
    zone_id: UUID
    address_text: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    parcel_capacity: int | None
    is_active: bool


class ScheduleCreate(BaseModel):
    service_type: str = Field(min_length=1, max_length=20)
    weekday: int = Field(ge=0, le=6)
    starts_at: time
    ends_at: time
    effective_from: date | None = None
    effective_to: date | None = None


class ScheduleRead(ScheduleCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    station_id: UUID
    is_active: bool


class MerchantCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    legal_name: str = Field(min_length=1, max_length=180)
    trading_name: str | None = Field(default=None, max_length=180)


class MerchantRead(MerchantCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str


class MerchantUserAssign(BaseModel):
    user_id: UUID


class DriverCreate(BaseModel):
    user_id: UUID
    license_number: str | None = Field(default=None, max_length=80)


class DriverRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    user_id: UUID
    license_number: str | None
    status: str


class VehicleCreate(BaseModel):
    plate_number: str = Field(min_length=1, max_length=40)
    make: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    color: str | None = Field(default=None, max_length=40)
    parcel_capacity: int | None = Field(default=None, ge=1)


class VehicleRead(VehicleCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    is_active: bool


class DriverVehicleAssign(BaseModel):
    vehicle_id: UUID
