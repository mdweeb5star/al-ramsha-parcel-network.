from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.core.security import hash_password
from app.db.session import get_db
from app.models.finance import (
    MerchantSubscription,
    SubscriptionInvoice,
    SubscriptionPlan,
    SubscriptionUsage,
)
from app.models.identity import Permission, Role, Station, User
from app.models.network import (
    DriverProfile,
    DriverVehicleAssignment,
    Merchant,
    MobileStationProfile,
    ServiceCity,
    ServiceZone,
    StationSchedule,
    Vehicle,
    merchant_customer_links,
    merchant_users,
)
from app.models.parcel import Customer
from app.schemas.network import (
    CityCreate,
    CityRead,
    DriverCreate,
    DriverProvisionCreate,
    DriverProvisionRead,
    DriverRead,
    DriverVehicleAssign,
    MerchantAccountSummaryRead,
    MerchantCreate,
    MerchantRead,
    MerchantUserAssign,
    PublicRateZoneRead,
    ScheduleCreate,
    ScheduleRead,
    StationCreate,
    StationRead,
    VehicleCreate,
    VehicleRead,
    ZoneCreate,
    ZoneRead,
)
from app.schemas.parcels import CustomerCreate, CustomerRead, MerchantCustomerPageRead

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


@router.get("/public/service-zones", response_model=list[PublicRateZoneRead], tags=["network"])
def list_public_service_zones(db: Session = Depends(get_db)):
    """List active bilingual service zones for customer rate lookup."""
    rows = db.execute(
        select(ServiceZone, ServiceCity)
        .join(ServiceCity, ServiceCity.id == ServiceZone.city_id)
        .where(ServiceZone.is_active.is_(True), ServiceCity.is_active.is_(True))
        .order_by(ServiceCity.code, ServiceZone.code)
    )
    return [
        {
            "id": zone.id,
            "city_code": city.code,
            "city_name_en": city.name_en,
            "city_name_ar": city.name_ar,
            "zone_code": zone.code,
            "zone_name_en": zone.name_en,
            "zone_name_ar": zone.name_ar,
        }
        for zone, city in rows
    ]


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


@router.get(
    "/merchants/{merchant_id}/account-summary",
    response_model=MerchantAccountSummaryRead,
    tags=["merchants"],
)
def merchant_account_summary(
    merchant_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.create")),
):
    if db.get(Merchant, merchant_id) is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")
    permission_keys = {permission.key for role in user.roles for permission in role.permissions}
    if "merchant.manage" not in permission_keys and db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id,
            merchant_users.c.user_id == user.id,
        )
    ).first() is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")

    subscription = db.scalar(
        select(MerchantSubscription)
        .where(MerchantSubscription.merchant_id == merchant_id)
        .order_by(MerchantSubscription.starts_on.desc(), MerchantSubscription.created_at.desc())
        .limit(1)
    )

    if subscription is None:
        return MerchantAccountSummaryRead(
            merchant_id=merchant_id, subscription=None, current_month_usage=0, invoices=[]
        )
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None:
        raise HTTPException(status_code=409, detail="subscription_plan_missing")
    now = datetime.now(UTC)
    month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
    if now.month == 12:
        next_month = datetime(now.year + 1, 1, 1, tzinfo=UTC)
    else:
        next_month = datetime(now.year, now.month + 1, 1, tzinfo=UTC)
    usage = db.scalar(
        select(func.count(SubscriptionUsage.id)).where(
            SubscriptionUsage.subscription_id == subscription.id,
            SubscriptionUsage.recorded_at >= month_start,
            SubscriptionUsage.recorded_at < next_month,
        )
    ) or 0
    invoices = list(
        db.scalars(
            select(SubscriptionInvoice)
            .where(SubscriptionInvoice.subscription_id == subscription.id)
            .order_by(SubscriptionInvoice.period_start.desc())
            .limit(24)
        )
    )
    return MerchantAccountSummaryRead(
        merchant_id=merchant_id,
        subscription={
            "id": subscription.id,
            "status": subscription.status,
            "plan_code": plan.code,
            "plan_name": plan.name,
            "currency": plan.currency,
            "monthly_fee_minor": plan.monthly_fee_minor,
            "parcel_allowance": plan.parcel_allowance,
            "starts_on": subscription.starts_on,
            "ends_on": subscription.ends_on,
        },
        current_month_usage=usage,
        invoices=invoices,
    )


def _require_merchant_access(db: Session, user: User, merchant_id: UUID) -> None:
    if db.get(Merchant, merchant_id) is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")
    permission_keys = {permission.key for role in user.roles for permission in role.permissions}
    if "merchant.manage" not in permission_keys and db.execute(
        select(merchant_users.c.user_id).where(
            merchant_users.c.merchant_id == merchant_id,
            merchant_users.c.user_id == user.id,
        )
    ).first() is None:
        raise HTTPException(status_code=404, detail="merchant_not_found")


@router.get(
    "/merchants/{merchant_id}/stations",
    response_model=list[StationRead],
    tags=["merchants", "network"],
)
def list_merchant_stations(
    merchant_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.create")),
):
    _require_merchant_access(db, user, merchant_id)
    return [
        _station_read(station, profile)
        for station, profile in db.execute(
            select(Station, MobileStationProfile)
            .join(MobileStationProfile)
            .where(Station.is_active.is_(True), MobileStationProfile.is_active.is_(True))
            .order_by(Station.code)
        ).all()
    ]


@router.get(
    "/merchants/{merchant_id}/customers",
    response_model=MerchantCustomerPageRead,
    tags=["merchants", "customers"],
)
def list_merchant_customers(
    merchant_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("customer.read")),
):
    _require_merchant_access(db, user, merchant_id)
    base_query = (
        select(Customer)
        .join(merchant_customer_links, merchant_customer_links.c.customer_id == Customer.id)
        .where(merchant_customer_links.c.merchant_id == merchant_id)
    )
    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    items = list(
        db.scalars(
            base_query.order_by(Customer.name, Customer.id).offset(offset).limit(limit)
        )
    )
    return MerchantCustomerPageRead(items=items, total=total, offset=offset, limit=limit)


@router.post(
    "/merchants/{merchant_id}/customers",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
    tags=["merchants", "customers"],
)
def create_merchant_customer(
    merchant_id: UUID,
    payload: CustomerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("customer.create")),
):
    _require_merchant_access(db, user, merchant_id)
    customer = Customer(**payload.model_dump())
    db.add(customer)
    db.flush()
    db.execute(
        merchant_customer_links.insert().values(
            merchant_id=merchant_id,
            customer_id=customer.id,
        )
    )
    db.commit()
    db.refresh(customer)
    return customer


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


@router.post(
    "/drivers/provision",
    response_model=DriverProvisionRead,
    status_code=status.HTTP_201_CREATED,
    tags=["fleet"],
)
def provision_driver(
    payload: DriverProvisionCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(require_permission("fleet.manage")),
):
    email = payload.email.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(422, "valid_email_required")
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(409, "user_email_already_exists")

    station = db.scalar(
        select(Station)
        .join(MobileStationProfile, MobileStationProfile.station_id == Station.id)
        .where(
            func.lower(Station.code) == payload.station_code.strip().lower(),
            Station.is_active.is_(True),
            MobileStationProfile.is_active.is_(True),
        )
    )
    if station is None:
        raise HTTPException(422, "active_mobile_station_not_found")

    driver_role = db.scalar(select(Role).where(Role.key == "driver"))
    if driver_role is None:
        driver_role = Role(key="driver", name="Driver")
        db.add(driver_role)
        db.flush()
    driver_permissions = list(
        db.scalars(
            select(Permission).where(Permission.key.in_(["delivery.operate", "cod.collect"]))
        )
    )
    permission_keys = {permission.key for permission in driver_permissions}
    if "delivery.operate" not in permission_keys:
        raise HTTPException(503, "driver_permissions_not_configured")
    unexpected_permissions = {permission.key for permission in driver_role.permissions} - {
        "delivery.operate",
        "cod.collect",
    }
    if unexpected_permissions:
        raise HTTPException(503, "driver_role_permissions_misconfigured")
    for permission in driver_permissions:
        if permission not in driver_role.permissions:
            driver_role.permissions.append(permission)

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
        station_id=station.id,
        roles=[driver_role],
    )
    try:
        db.add(user)
        db.flush()
        profile = DriverProfile(
            user_id=user.id,
            license_number=payload.license_number,
            phone_number=payload.phone_number.strip(),
            status="active",
        )
        db.add(profile)
        db.commit()
        db.refresh(user)
        db.refresh(profile)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "duplicate_or_invalid_record") from None
    return DriverProvisionRead(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone_number=profile.phone_number,
        station_id=station.id,
        station_code=station.code,
        status=profile.status,
    )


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
