import hashlib
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.models.driver import (
    DeliveryAttempt,
    DeliveryRun,
    DeliveryRunParcel,
    DriverShift,
    ReturnAuthorization,
)
from app.models.finance import HomeDeliveryPayment, MerchantHomeDeliveryCharge
from app.models.identity import Station, User
from app.models.network import DriverProfile, MobileStationProfile, StationSchedule
from app.models.parcel import (
    Customer,
    Parcel,
    ParcelDimensions,
    ParcelEvent,
    ParcelItem,
    ParcelLabel,
    ParcelStatus,
)
from app.schemas.driver import (
    DeliveryAttemptComplete,
    DeliveryRunAddParcel,
    DeliveryRunCreate,
    DeliveryRunDispatch,
    DriverParcelIntakeCreate,
    DriverShiftEnd,
    DriverShiftStart,
    ReturnAuthorizationCreate,
    ReturnDispatch,
)
from app.schemas.network import ScheduleRead, StationRead
from app.schemas.parcels import ParcelTransition
from app.services.finance import collect_home_delivery_fee, record_merchant_home_delivery_charge
from app.services.parcels import ensure_station_scope, transition_parcel
from app.services.warehouse import _parcel_by_tracking, _station


def create_delivery_run(db: Session, user: User, payload: DeliveryRunCreate) -> DeliveryRun:
    station = _station(db, payload.station_id)
    ensure_station_scope(user, (station.id,))
    driver = db.get(User, payload.driver_id)
    driver_permission_keys = (
        {permission.key for role in driver.roles for permission in role.permissions}
        if driver is not None
        else set()
    )
    if (
        driver is None
        or not driver.is_active
        or driver.station_id not in {None, station.id}
        or "delivery.operate" not in driver_permission_keys
    ):
        raise HTTPException(status_code=422, detail="driver_must_be_active_at_run_station")
    run = DeliveryRun(
        code=f"DR-{uuid4().hex[:12].upper()}",
        station_id=station.id,
        driver_id=driver.id,
        created_by=user.id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def list_driver_runs(db: Session, user: User) -> list[DeliveryRun]:
    return list(
        db.scalars(
            select(DeliveryRun)
            .where(DeliveryRun.driver_id == user.id)
            .order_by(DeliveryRun.created_at.desc())
        )
    )


def read_delivery_run(db: Session, user: User, run_id: UUID) -> dict:
    run = db.get(DeliveryRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="delivery_run_not_found")
    if run.driver_id != user.id:
        permission_keys = {permission.key for role in user.roles for permission in role.permissions}
        if "delivery.manage" not in permission_keys:
            raise HTTPException(status_code=404, detail="delivery_run_not_found")
    ensure_station_scope(user, (run.station_id,))
    parcels = []
    items = db.scalars(select(DeliveryRunParcel).where(DeliveryRunParcel.run_id == run.id))
    for item in items:
        parcel = db.get(Parcel, item.parcel_id)
        customer = db.get(Customer, parcel.recipient_id)
        attempts_used = (
            db.scalar(
                select(func.count())
                .select_from(DeliveryAttempt)
                .where(DeliveryAttempt.parcel_id == parcel.id)
            )
            or 0
        )
        parcels.append(
            {
                "parcel_id": parcel.id,
                "tracking_number": parcel.tracking_number,
                "status": parcel.status,
                "parcel_version": parcel.version,
                "attempts_used": attempts_used,
                "attempts_remaining": max(0, 2 - attempts_used),
                "recipient_name": customer.name,
                "recipient_phone": customer.phone,
                "recipient_address": customer.address_text,
                "special_handling_notes": parcel.special_handling_notes,
                "home_delivery_payer": parcel.home_delivery_payer,
            }
        )
    return {
        "id": run.id,
        "code": run.code,
        "station_id": run.station_id,
        "driver_id": run.driver_id,
        "status": run.status,
        "version": run.version,
        "created_at": run.created_at,
        "dispatched_at": run.dispatched_at,
        "completed_at": run.completed_at,
        "parcels": parcels,
    }


def read_driver_home(db: Session, user: User) -> dict:
    profile = db.get(DriverProfile, user.id)
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=403, detail="active_driver_profile_required")
    station = db.get(Station, user.station_id) if user.station_id else None
    station_profile = db.get(MobileStationProfile, user.station_id) if user.station_id else None
    station_read = None
    schedules: list[ScheduleRead] = []
    if station is not None and station_profile is not None:
        station_read = StationRead(
            id=station.id,
            code=station.code,
            name=station.name,
            zone_id=station_profile.zone_id,
            address_text=station_profile.address_text,
            latitude=station_profile.latitude,
            longitude=station_profile.longitude,
            parcel_capacity=station_profile.parcel_capacity,
            is_active=station.is_active and station_profile.is_active,
        )
        schedules = list(
            db.scalars(
                select(StationSchedule)
                .where(
                    StationSchedule.station_id == station.id,
                    StationSchedule.is_active.is_(True),
                )
                .order_by(StationSchedule.weekday, StationSchedule.starts_at)
            )
        )
    return {
        "user_id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "station": station_read,
        "schedules": schedules,
        "license_number": profile.license_number,
        "driver_status": profile.status,
    }


def read_active_driver_shift(db: Session, user: User) -> DriverShift | None:
    return db.scalar(
        select(DriverShift)
        .where(DriverShift.driver_id == user.id, DriverShift.ended_at.is_(None))
        .order_by(DriverShift.started_at.desc())
    )


def start_driver_shift(db: Session, user: User, payload: DriverShiftStart) -> DriverShift:
    profile = db.get(DriverProfile, user.id)
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=403, detail="active_driver_profile_required")
    if user.station_id is None:
        raise HTTPException(status_code=409, detail="driver_station_assignment_required")
    repeated = db.scalar(
        select(DriverShift).where(DriverShift.start_client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if repeated.driver_id != user.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return repeated
    if read_active_driver_shift(db, user) is not None:
        raise HTTPException(status_code=409, detail="driver_shift_already_active")
    station = db.get(Station, user.station_id)
    station_profile = db.get(MobileStationProfile, user.station_id)
    if (
        station is None
        or not station.is_active
        or station_profile is None
        or not station_profile.is_active
    ):
        raise HTTPException(status_code=409, detail="active_driver_station_required")
    shift = DriverShift(
        driver_id=user.id,
        station_id=user.station_id,
        start_client_event_id=payload.client_event_id,
    )
    db.add(shift)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        repeated = db.scalar(
            select(DriverShift).where(DriverShift.start_client_event_id == payload.client_event_id)
        )
        if repeated is not None and repeated.driver_id == user.id:
            return repeated
        raise HTTPException(status_code=409, detail="driver_shift_start_conflict") from None
    db.refresh(shift)
    return shift


def end_driver_shift(
    db: Session, user: User, shift_id: UUID, payload: DriverShiftEnd
) -> DriverShift:
    shift = db.get(DriverShift, shift_id)
    if shift is None or shift.driver_id != user.id:
        raise HTTPException(status_code=404, detail="driver_shift_not_found")
    repeated = db.scalar(
        select(DriverShift).where(DriverShift.end_client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if repeated.id != shift.id or repeated.driver_id != user.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return repeated
    if shift.ended_at is not None:
        raise HTTPException(status_code=409, detail="driver_shift_already_ended")
    if shift.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_driver_shift_version")
    shift.ended_at = datetime.now(UTC)
    shift.end_client_event_id = payload.client_event_id
    shift.version += 1
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="driver_shift_end_conflict") from None
    db.refresh(shift)
    return shift


def lookup_driver_parcel(db: Session, user: User, tracking_number: str) -> dict:
    if user.station_id is None:
        raise HTTPException(status_code=409, detail="driver_station_assignment_required")
    parcel = db.scalar(select(Parcel).where(Parcel.tracking_number == tracking_number))
    if parcel is None or user.station_id not in {
        parcel.origin_station_id,
        parcel.destination_station_id,
    }:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    return {
        "id": parcel.id,
        "tracking_number": parcel.tracking_number,
        "status": parcel.status,
        "version": parcel.version,
        "origin_station_id": parcel.origin_station_id,
        "destination_station_id": parcel.destination_station_id,
    }


def list_driver_intake_stations(db: Session, user: User) -> list[StationRead]:
    _require_driver_intake_shift(db, user)
    rows = db.execute(
        select(Station, MobileStationProfile)
        .join(MobileStationProfile, MobileStationProfile.station_id == Station.id)
        .where(Station.is_active.is_(True), MobileStationProfile.is_active.is_(True))
        .order_by(Station.name, Station.code)
    ).all()
    return [
        StationRead(
            id=station.id,
            code=station.code,
            name=station.name,
            zone_id=profile.zone_id,
            address_text=profile.address_text,
            latitude=profile.latitude,
            longitude=profile.longitude,
            parcel_capacity=profile.parcel_capacity,
            is_active=True,
        )
        for station, profile in rows
    ]


def _require_driver_intake_shift(db: Session, user: User) -> Station:
    profile = db.get(DriverProfile, user.id)
    if profile is None or profile.status != "active":
        raise HTTPException(status_code=403, detail="active_driver_profile_required")
    if user.station_id is None:
        raise HTTPException(status_code=409, detail="driver_station_assignment_required")
    station = db.get(Station, user.station_id)
    station_profile = db.get(MobileStationProfile, user.station_id)
    shift = read_active_driver_shift(db, user)
    if (
        station is None
        or not station.is_active
        or station_profile is None
        or not station_profile.is_active
        or shift is None
        or shift.station_id != station.id
    ):
        raise HTTPException(status_code=409, detail="active_driver_shift_required")
    return station


def register_driver_parcel(db: Session, user: User, payload: DriverParcelIntakeCreate) -> dict:
    origin = _require_driver_intake_shift(db, user)
    repeated = db.scalar(
        select(ParcelEvent).where(ParcelEvent.client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if (
            repeated.actor_id != user.id
            or repeated.from_status is not None
            or repeated.to_status != ParcelStatus.REGISTERED.value
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        existing_parcel = db.get(Parcel, repeated.parcel_id)
        if existing_parcel is None or existing_parcel.origin_station_id != origin.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return _driver_parcel_intake_result(db, existing_parcel)

    destination = db.get(Station, payload.destination_station_id)
    destination_profile = db.get(MobileStationProfile, payload.destination_station_id)
    if (
        destination is None
        or not destination.is_active
        or destination_profile is None
        or not destination_profile.is_active
    ):
        raise HTTPException(status_code=422, detail="destination_station_not_found")

    sender = Customer(**payload.sender.model_dump())
    recipient = Customer(**payload.recipient.model_dump())
    db.add_all([sender, recipient])
    db.flush()

    tracking_number = payload.tracking_number or uuid4().hex.upper()
    parcel = Parcel(
        tracking_number=tracking_number,
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=origin.id,
        destination_station_id=destination.id,
        special_handling_notes=payload.special_handling_notes,
    )
    db.add(parcel)
    db.flush()
    for item in payload.items:
        db.add(ParcelItem(parcel_id=parcel.id, **item.model_dump()))
    if payload.dimensions is not None:
        db.add(ParcelDimensions(parcel_id=parcel.id, **payload.dimensions.model_dump()))
    db.add(
        ParcelLabel(
            parcel_id=parcel.id,
            barcode_value=tracking_number,
            qr_payload=tracking_number,
        )
    )
    db.add(
        ParcelEvent(
            client_event_id=payload.client_event_id,
            parcel_id=parcel.id,
            actor_id=user.id,
            station_id=origin.id,
            from_status=None,
            to_status=ParcelStatus.REGISTERED.value,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        repeated = db.scalar(
            select(ParcelEvent).where(ParcelEvent.client_event_id == payload.client_event_id)
        )
        if repeated is not None and repeated.actor_id == user.id:
            existing_parcel = db.get(Parcel, repeated.parcel_id)
            if existing_parcel is not None and repeated.to_status == ParcelStatus.REGISTERED.value:
                return _driver_parcel_intake_result(db, existing_parcel)
        if payload.tracking_number is not None and db.scalar(
            select(Parcel.id).where(Parcel.tracking_number == payload.tracking_number)
        ):
            raise HTTPException(status_code=409, detail="tracking_number_conflict") from None
        raise HTTPException(status_code=409, detail="parcel_intake_conflict") from None
    db.refresh(parcel)
    return _driver_parcel_intake_result(db, parcel)


def _driver_parcel_intake_result(db: Session, parcel: Parcel) -> dict:
    label = db.scalar(select(ParcelLabel).where(ParcelLabel.parcel_id == parcel.id))
    if label is None:
        raise HTTPException(status_code=409, detail="parcel_label_not_available")
    return {
        "parcel": parcel,
        "label": {
            "tracking_number": parcel.tracking_number,
            "barcode_value": label.barcode_value,
            "qr_payload": label.qr_payload,
            "created_at": label.created_at,
        },
    }


def add_delivery_run_parcel(
    db: Session, user: User, run_id: UUID, payload: DeliveryRunAddParcel
) -> DeliveryRun:
    run = db.get(DeliveryRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="delivery_run_not_found")
    ensure_station_scope(user, (run.station_id,))
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="delivery_run_not_open")
    if run.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_delivery_run_version")
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    if parcel.destination_station_id != run.station_id or parcel.status not in {
        ParcelStatus.AT_DESTINATION_STATION,
        ParcelStatus.READY_FOR_COLLECTION,
        ParcelStatus.DELIVERY_FAILED,
    }:
        raise HTTPException(status_code=409, detail="parcel_not_eligible_for_delivery_run")
    run.version += 1
    db.add(DeliveryRunParcel(run_id=run.id, parcel_id=parcel.id))
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="delivery_run_parcel_conflict") from None
    db.refresh(run)
    return run


def dispatch_delivery_run(
    db: Session, user: User, run_id: UUID, payload: DeliveryRunDispatch
) -> DeliveryRun:
    run = db.get(DeliveryRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="delivery_run_not_found")
    ensure_station_scope(user, (run.station_id,))
    if run.dispatch_client_event_id == payload.client_event_id:
        return run
    if run.status == "dispatched":
        raise HTTPException(status_code=409, detail="delivery_run_already_dispatched")
    if run.status != "draft":
        raise HTTPException(status_code=409, detail="delivery_run_not_dispatchable")
    if run.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_delivery_run_version")
    items = list(db.scalars(select(DeliveryRunParcel).where(DeliveryRunParcel.run_id == run.id)))
    if not items:
        raise HTTPException(status_code=409, detail="empty_delivery_run")
    for item in items:
        parcel = db.get(Parcel, item.parcel_id)
        if parcel is None or parcel.status not in {
            ParcelStatus.AT_DESTINATION_STATION,
            ParcelStatus.READY_FOR_COLLECTION,
            ParcelStatus.DELIVERY_FAILED,
        }:
            raise HTTPException(status_code=409, detail="delivery_run_parcel_state_conflict")
        attempts = db.scalar(
            select(func.count())
            .select_from(DeliveryAttempt)
            .where(DeliveryAttempt.parcel_id == parcel.id)
        )
        if attempts >= 2:
            raise HTTPException(status_code=409, detail="delivery_attempt_limit_reached")
        attempt = DeliveryAttempt(
            run_id=run.id,
            parcel_id=parcel.id,
            driver_id=run.driver_id,
            attempt_number=attempts + 1,
        )
        db.add(attempt)
        transition_parcel(
            db,
            user,
            parcel,
            ParcelTransition(
                client_event_id=uuid5(payload.client_event_id, str(parcel.id)),
                to_status=ParcelStatus.OUT_FOR_DELIVERY,
                expected_version=parcel.version,
                station_id=run.station_id,
            ),
            commit=False,
        )
    run.status = "dispatched"
    run.dispatch_client_event_id = payload.client_event_id
    run.dispatched_at = datetime.now(UTC)
    run.version += 1
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="delivery_run_dispatch_conflict") from None
    db.refresh(run)
    return run


def complete_delivery_attempt(
    db: Session,
    user: User,
    run_id: UUID,
    parcel_id: UUID,
    payload: DeliveryAttemptComplete,
) -> dict:
    run = db.get(DeliveryRun, run_id)
    parcel = db.get(Parcel, parcel_id)
    if run is None or parcel is None:
        raise HTTPException(status_code=404, detail="delivery_item_not_found")
    ensure_station_scope(user, (run.station_id,))
    if run.driver_id != user.id:
        raise HTTPException(status_code=403, detail="driver_not_assigned_to_run")
    if (
        db.scalar(
            select(DeliveryRunParcel).where(
                DeliveryRunParcel.run_id == run.id,
                DeliveryRunParcel.parcel_id == parcel.id,
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="parcel_not_in_delivery_run")
    repeated = db.scalar(
        select(DeliveryAttempt).where(DeliveryAttempt.client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if (
            repeated.run_id != run.id
            or repeated.parcel_id != parcel.id
            or repeated.driver_id != user.id
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        payment = db.scalar(
            select(HomeDeliveryPayment).where(HomeDeliveryPayment.parcel_id == parcel.id)
        )
        merchant_charge = db.scalar(
            select(MerchantHomeDeliveryCharge).where(
                MerchantHomeDeliveryCharge.parcel_id == parcel.id
            )
        )
        fee = payment or merchant_charge
        return {
            "parcel_id": parcel.id,
            "attempt_number": repeated.attempt_number,
            "attempt_status": repeated.status,
            "parcel_status": parcel.status,
            "parcel_version": parcel.version,
            "home_delivery_fee_amount_dinars": (
                f"{Decimal(fee.amount_minor) / 1000:.3f}" if fee else None
            ),
            "home_delivery_fee_currency": fee.currency if fee else None,
        }
    if run.status != "dispatched":
        raise HTTPException(status_code=409, detail="delivery_run_not_active")
    attempt = db.scalar(
        select(DeliveryAttempt).where(
            DeliveryAttempt.run_id == run.id,
            DeliveryAttempt.parcel_id == parcel.id,
            DeliveryAttempt.status == "in_progress",
        )
    )
    if attempt is None:
        raise HTTPException(status_code=409, detail="delivery_attempt_not_active")
    target = (
        ParcelStatus.DELIVERED if payload.outcome == "delivered" else ParcelStatus.DELIVERY_FAILED
    )
    if payload.outcome == "delivered" and parcel.home_delivery_payer == "recipient":
        if payload.home_delivery_payment_method is None:
            raise HTTPException(status_code=422, detail="home_delivery_payment_method_required")
    elif payload.home_delivery_payment_method is not None:
        raise HTTPException(status_code=422, detail="unexpected_home_delivery_payment_method")
    try:
        transition_parcel(
            db,
            user,
            parcel,
            ParcelTransition(
                client_event_id=payload.client_event_id,
                to_status=target,
                expected_version=payload.expected_parcel_version,
                station_id=run.station_id,
                reason=payload.failure_reason,
            ),
            commit=False,
        )
    except HTTPException:
        db.rollback()
        raise
    # Financial fee records reference this immutable delivery event directly.
    # Flush its UUID row before creating those records (SQLite's default test mode
    # does not enforce the foreign key, while PostgreSQL correctly does).
    db.flush()
    delivery_event_id = db.scalar(
        select(ParcelEvent.id).where(ParcelEvent.client_event_id == payload.client_event_id)
    )
    if delivery_event_id is None:
        db.rollback()
        raise HTTPException(status_code=500, detail="delivery_event_not_persisted")
    home_delivery_payment = None
    merchant_home_delivery_charge = None
    if payload.outcome == "delivered" and parcel.home_delivery_payer == "recipient":
        try:
            home_delivery_payment = collect_home_delivery_fee(
                db,
                user,
                parcel,
                delivery_event_id,
                payload.home_delivery_payment_method,
            )
        except HTTPException:
            db.rollback()
            raise
    elif payload.outcome == "delivered" and parcel.home_delivery_payer == "merchant":
        try:
            merchant_home_delivery_charge = record_merchant_home_delivery_charge(
                db, user, parcel, delivery_event_id
            )
        except HTTPException:
            db.rollback()
            raise
    attempt.status = payload.outcome
    attempt.client_event_id = payload.client_event_id
    attempt.failure_reason = payload.failure_reason
    attempt.notes = payload.notes
    attempt.proof_qr_digest = (
        hashlib.sha256(payload.proof_qr.encode("utf-8")).hexdigest()
        if payload.proof_qr is not None
        else None
    )
    attempt.completed_at = datetime.now(UTC)
    remaining = db.scalar(
        select(func.count())
        .select_from(DeliveryAttempt)
        .where(
            DeliveryAttempt.run_id == run.id,
            DeliveryAttempt.status == "in_progress",
            DeliveryAttempt.id != attempt.id,
        )
    )
    if remaining == 0:
        run.status = "completed"
        run.completed_at = datetime.now(UTC)
        run.version += 1
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="delivery_completion_conflict") from None
    db.refresh(parcel)
    return {
        "parcel_id": parcel.id,
        "attempt_number": attempt.attempt_number,
        "attempt_status": attempt.status,
        "parcel_status": parcel.status,
        "parcel_version": parcel.version,
        "home_delivery_fee_amount_dinars": (
            f"{Decimal(home_delivery_payment.amount_minor) / 1000:.3f}"
            if home_delivery_payment
            else f"{Decimal(merchant_home_delivery_charge.amount_minor) / 1000:.3f}"
            if merchant_home_delivery_charge
            else None
        ),
        "home_delivery_fee_currency": home_delivery_payment.currency
        if home_delivery_payment
        else merchant_home_delivery_charge.currency
        if merchant_home_delivery_charge
        else None,
    }


def record_return_authorization(
    db: Session, user: User, parcel_id: UUID, payload: ReturnAuthorizationCreate
) -> ReturnAuthorization:
    parcel = db.get(Parcel, parcel_id)
    customer = db.get(Customer, payload.customer_id)
    if parcel is None or customer is None:
        raise HTTPException(status_code=404, detail="parcel_or_customer_not_found")
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    if customer.id not in {parcel.sender_id, parcel.recipient_id}:
        raise HTTPException(status_code=422, detail="customer_not_party_to_parcel")
    repeated = db.scalar(
        select(ReturnAuthorization).where(
            ReturnAuthorization.client_event_id == payload.client_event_id
        )
    )
    if repeated is not None:
        if repeated.parcel_id != parcel.id or repeated.customer_id != customer.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return repeated
    if parcel.status in {
        ParcelStatus.DELIVERED,
        ParcelStatus.CANCELLED,
        ParcelStatus.RETURNED_TO_SENDER,
        ParcelStatus.RETURN_IN_TRANSIT,
    }:
        raise HTTPException(status_code=409, detail="parcel_not_returnable")
    if (
        db.scalar(select(ReturnAuthorization).where(ReturnAuthorization.parcel_id == parcel.id))
        is not None
    ):
        raise HTTPException(status_code=409, detail="return_already_authorized")
    authorization = ReturnAuthorization(
        parcel_id=parcel.id,
        customer_id=customer.id,
        recorded_by=user.id,
        client_event_id=payload.client_event_id,
        notes=payload.notes,
    )
    db.add(authorization)
    db.commit()
    db.refresh(authorization)
    return authorization


def dispatch_customer_return(
    db: Session, user: User, parcel_id: UUID, payload: ReturnDispatch
) -> Parcel:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    ensure_station_scope(user, (parcel.destination_station_id,))
    authorization = db.scalar(
        select(ReturnAuthorization).where(ReturnAuthorization.parcel_id == parcel.id)
    )
    if authorization is None:
        raise HTTPException(status_code=409, detail="customer_return_authorization_required")
    if authorization.dispatched_at is not None:
        if authorization.dispatch_client_event_id == payload.client_event_id:
            return parcel
        raise HTTPException(status_code=409, detail="return_already_dispatched")
    event_id = payload.client_event_id
    try:
        if parcel.status == ParcelStatus.DELIVERY_FAILED:
            transition_parcel(
                db,
                user,
                parcel,
                ParcelTransition(
                    client_event_id=uuid5(event_id, "return-to-destination"),
                    to_status=ParcelStatus.AT_DESTINATION_STATION,
                    expected_version=payload.expected_parcel_version,
                    station_id=parcel.destination_station_id,
                ),
                commit=False,
            )
        elif parcel.status not in {
            ParcelStatus.AT_DESTINATION_STATION,
            ParcelStatus.READY_FOR_COLLECTION,
        }:
            raise HTTPException(status_code=409, detail="parcel_not_at_return_station")
        transition_parcel(
            db,
            user,
            parcel,
            ParcelTransition(
                client_event_id=uuid5(event_id, "return-dispatch"),
                to_status=ParcelStatus.RETURN_IN_TRANSIT,
                expected_version=parcel.version,
                station_id=parcel.destination_station_id,
                reason="customer_authorized_return",
            ),
            commit=False,
        )
    except HTTPException:
        db.rollback()
        raise
    authorization.dispatch_client_event_id = event_id
    authorization.dispatched_at = datetime.now(UTC)
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="return_dispatch_conflict") from None
    db.refresh(parcel)
    return parcel
