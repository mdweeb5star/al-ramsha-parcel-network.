from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import Station, User
from app.models.network import (
    DriverProfile,
    DriverVehicleAssignment,
    Merchant,
    MobileStationProfile,
    ServiceCity,
    ServiceZone,
    StationSchedule,
    Vehicle,
    merchant_users,
)
from app.schemas.network import (
    CityCreate,
    CityRead,
    DriverCreate,
    DriverRead,
    DriverVehicleAssign,
    MerchantCreate,
    MerchantRead,
    MerchantUserAssign,
    ScheduleCreate,
    ScheduleRead,
    StationCreate,
    StationRead,
    VehicleCreate,
    VehicleRead,
    ZoneCreate,
    ZoneRead,
)

router = APIRouter()


@router.get("/service-cities", response_model=list[CityRead], tags=["network"])
def list_cities(
    db: Session = Depends(get_db), _u: User = Depends(require_permission("network.read"))
):
    return list(db.scalars(select(ServiceCity).order_by(ServiceCity.code)))


@router.post(
    "/service-cities",
    response_model=CityRead,
    status_code=status.HTTP_201_CREATED,
    tags=["network"],
)
def create_city(
    payload: CityCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("network.manage")),
):
    row = ServiceCity(**payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.get("/service-cities/{city_id}/zones", response_model=list[ZoneRead], tags=["network"])
def list_zones(
    city_id: UUID,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("network.read")),
):
    return list(
        db.scalars(
            select(ServiceZone).where(ServiceZone.city_id == city_id).order_by(ServiceZone.code)
        )
    )


@router.post(
    "/service-cities/{city_id}/zones",
    response_model=ZoneRead,
    status_code=status.HTTP_201_CREATED,
    tags=["network"],
)
def create_zone(
    city_id: UUID,
    payload: ZoneCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("network.manage")),
):
    if db.get(ServiceCity, city_id) is None:
        raise HTTPException(404, "city_not_found")
    row = ServiceZone(city_id=city_id, **payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.get("/mobile-stations", response_model=list[StationRead], tags=["network"])
def list_stations(
    db: Session = Depends(get_db), _u: User = Depends(require_permission("network.read"))
):
    return [
        _station_read(station, profile)
        for station, profile in db.execute(
            select(Station, MobileStationProfile).join(MobileStationProfile)
        ).all()
    ]


@router.post(
    "/mobile-stations",
    response_model=StationRead,
    status_code=status.HTTP_201_CREATED,
    tags=["network"],
)
def create_station(
    payload: StationCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("network.manage")),
):
    if db.get(ServiceZone, payload.zone_id) is None:
        raise HTTPException(422, "zone_not_found")
    station = Station(code=payload.code, name=payload.name)
    db.add(station)
    db.flush()
    profile = MobileStationProfile(
        station_id=station.id, **payload.model_dump(exclude={"code", "name"})
    )
    db.add(profile)
    db.commit()
    return _station_read(station, profile)


@router.get(
    "/mobile-stations/{station_id}/schedules", response_model=list[ScheduleRead], tags=["network"]
)
def list_schedules(
    station_id: UUID,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("network.read")),
):
    return list(
        db.scalars(
            select(StationSchedule)
            .where(StationSchedule.station_id == station_id)
            .order_by(StationSchedule.weekday, StationSchedule.starts_at)
        )
    )


@router.post(
    "/mobile-stations/{station_id}/schedules",
    response_model=ScheduleRead,
    status_code=status.HTTP_201_CREATED,
    tags=["network"],
)
def create_schedule(
    station_id: UUID,
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("schedule.manage")),
):
    if db.get(MobileStationProfile, station_id) is None:
        raise HTTPException(404, "station_not_found")
    if payload.ends_at <= payload.starts_at or (
        payload.effective_to
        and payload.effective_from
        and payload.effective_to < payload.effective_from
    ):
        raise HTTPException(422, "invalid_schedule_window")
    row = StationSchedule(station_id=station_id, **payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.get("/merchants", response_model=list[MerchantRead], tags=["merchants"])
def list_merchants(
    db: Session = Depends(get_db), _u: User = Depends(require_permission("merchant.manage"))
):
    return list(db.scalars(select(Merchant).order_by(Merchant.code)))


@router.post(
    "/merchants",
    response_model=MerchantRead,
    status_code=status.HTTP_201_CREATED,
    tags=["merchants"],
)
def create_merchant(
    payload: MerchantCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("merchant.manage")),
):
    row = Merchant(**payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.post(
    "/merchants/{merchant_id}/users", status_code=status.HTTP_204_NO_CONTENT, tags=["merchants"]
)
def assign_merchant_user(
    merchant_id: UUID,
    payload: MerchantUserAssign,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("merchant.manage")),
):
    if db.get(Merchant, merchant_id) is None or db.get(User, payload.user_id) is None:
        raise HTTPException(404, "merchant_or_user_not_found")
    exists = db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id, merchant_users.c.user_id == payload.user_id
        )
    ).first()
    if not exists:
        db.execute(merchant_users.insert().values(merchant_id=merchant_id, user_id=payload.user_id))
        db.commit()
    return None


@router.get("/drivers", response_model=list[DriverRead], tags=["fleet"])
def list_drivers(
    db: Session = Depends(get_db), _u: User = Depends(require_permission("fleet.manage"))
):
    return list(db.scalars(select(DriverProfile).order_by(DriverProfile.created_at)))


@router.post(
    "/drivers", response_model=DriverRead, status_code=status.HTTP_201_CREATED, tags=["fleet"]
)
def create_driver(
    payload: DriverCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("fleet.manage")),
):
    user = db.get(User, payload.user_id)
    if user is None or not user.is_active:
        raise HTTPException(422, "active_user_required")
    keys = {p.key for role in user.roles for p in role.permissions}
    if "delivery.operate" not in keys:
        raise HTTPException(422, "driver_role_required")
    row = DriverProfile(**payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.get("/vehicles", response_model=list[VehicleRead], tags=["fleet"])
def list_vehicles(
    db: Session = Depends(get_db), _u: User = Depends(require_permission("fleet.manage"))
):
    return list(db.scalars(select(Vehicle).order_by(Vehicle.plate_number)))


@router.post(
    "/vehicles", response_model=VehicleRead, status_code=status.HTTP_201_CREATED, tags=["fleet"]
)
def create_vehicle(
    payload: VehicleCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("fleet.manage")),
):
    row = Vehicle(**payload.model_dump())
    db.add(row)
    return _save(db, row)


@router.post("/drivers/{driver_id}/vehicles", status_code=status.HTTP_201_CREATED, tags=["fleet"])
def assign_vehicle(
    driver_id: UUID,
    payload: DriverVehicleAssign,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("fleet.manage")),
):
    if db.get(DriverProfile, driver_id) is None or db.get(Vehicle, payload.vehicle_id) is None:
        raise HTTPException(404, "driver_or_vehicle_not_found")
    active = db.scalar(
        select(DriverVehicleAssignment).where(
            DriverVehicleAssignment.vehicle_id == payload.vehicle_id,
            DriverVehicleAssignment.ends_at.is_(None),
        )
    )
    if active is not None:
        raise HTTPException(409, "vehicle_already_assigned")
    row = DriverVehicleAssignment(
        driver_id=driver_id,
        vehicle_id=payload.vehicle_id,
        starts_at=datetime.now(UTC),
        created_by=user.id,
    )
    db.add(row)
    return _save(db, row)


def _save(db: Session, row):
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "duplicate_or_invalid_record") from None
    return row


def _station_read(station: Station, profile: MobileStationProfile):
    return StationRead(
        id=station.id,
        code=station.code,
        name=station.name,
        zone_id=profile.zone_id,
        address_text=profile.address_text,
        latitude=profile.latitude,
        longitude=profile.longitude,
        parcel_capacity=profile.parcel_capacity,
        is_active=station.is_active and profile.is_active,
    )
