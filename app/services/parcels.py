from collections.abc import Iterable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.models.identity import User
from app.models.network import Merchant, ServiceZone, merchant_customer_links, merchant_users
from app.models.parcel import (
    Customer,
    Parcel,
    ParcelDimensions,
    ParcelEvent,
    ParcelItem,
    ParcelLabel,
    ParcelStatus,
)
from app.schemas.parcels import ParcelCreate, ParcelTransition

ALLOWED_TRANSITIONS: dict[ParcelStatus, set[ParcelStatus]] = {
    ParcelStatus.REGISTERED: {ParcelStatus.COLLECTED, ParcelStatus.CANCELLED},
    ParcelStatus.COLLECTED: {ParcelStatus.AT_ORIGIN_STATION, ParcelStatus.CANCELLED},
    ParcelStatus.AT_ORIGIN_STATION: {ParcelStatus.SORTED, ParcelStatus.CANCELLED},
    ParcelStatus.SORTED: {ParcelStatus.IN_TRANSIT},
    ParcelStatus.IN_TRANSIT: {ParcelStatus.AT_DESTINATION_STATION},
    ParcelStatus.AT_DESTINATION_STATION: {
        ParcelStatus.READY_FOR_COLLECTION,
        ParcelStatus.OUT_FOR_DELIVERY,
        ParcelStatus.RETURN_IN_TRANSIT,
    },
    ParcelStatus.READY_FOR_COLLECTION: {
        ParcelStatus.COLLECTED_BY_RECIPIENT,
        ParcelStatus.OUT_FOR_DELIVERY,
        ParcelStatus.RETURN_IN_TRANSIT,
    },
    ParcelStatus.COLLECTED_BY_RECIPIENT: set(),
    ParcelStatus.OUT_FOR_DELIVERY: {ParcelStatus.DELIVERED, ParcelStatus.DELIVERY_FAILED},
    ParcelStatus.DELIVERY_FAILED: {
        ParcelStatus.OUT_FOR_DELIVERY,
        ParcelStatus.AT_DESTINATION_STATION,
    },
    ParcelStatus.RETURN_IN_TRANSIT: {ParcelStatus.RETURNED_TO_SENDER},
    ParcelStatus.DELIVERED: set(),
    ParcelStatus.CANCELLED: set(),
    ParcelStatus.RETURNED_TO_SENDER: set(),
}


def ensure_station_scope(user: User, station_ids: Iterable[UUID]) -> None:
    """A station-bound user may act only on parcels at their assigned station."""
    if user.station_id is not None and user.station_id not in set(station_ids):
        raise HTTPException(status_code=404, detail="parcel_not_found")


def create_parcel(
    db: Session, user: User, payload: ParcelCreate, *, commit: bool = True
) -> Parcel:
    ensure_station_scope(user, (payload.origin_station_id,))
    if (
        db.get(Customer, payload.sender_id) is None
        or db.get(Customer, payload.recipient_id) is None
    ):
        raise HTTPException(status_code=422, detail="customer_not_found")
    permission_keys = {p.key for role in user.roles for p in role.permissions}
    data = payload.model_dump(exclude={"items", "dimensions"})
    if data["merchant_id"] is not None:
        merchant = db.get(Merchant, data["merchant_id"])
        if merchant is None:
            raise HTTPException(status_code=422, detail="merchant_not_found")
        is_member = (
            db.execute(
                select(merchant_users.c.user_id).where(
                    merchant_users.c.merchant_id == merchant.id,
                    merchant_users.c.user_id == user.id,
                )
            ).first()
            is not None
        )
        if "merchant.manage" not in permission_keys and not is_member:
            raise HTTPException(status_code=404, detail="merchant_not_found")
        if "merchant.manage" not in permission_keys:
            linked_customer_ids = set(
                db.scalars(
                    select(merchant_customer_links.c.customer_id).where(
                        merchant_customer_links.c.merchant_id == merchant.id,
                        merchant_customer_links.c.customer_id.in_(
                            [payload.sender_id, payload.recipient_id]
                        ),
                    )
                )
            )
            if linked_customer_ids != {payload.sender_id, payload.recipient_id}:
                raise HTTPException(status_code=404, detail="merchant_customer_not_found")
    if (
        data["destination_zone_id"] is not None
        and db.get(ServiceZone, data["destination_zone_id"]) is None
    ):
        raise HTTPException(status_code=422, detail="destination_zone_not_found")
    if data["tracking_number"] is None:
        data["tracking_number"] = uuid4().hex.upper()
    parcel = Parcel(**data)
    db.add(parcel)
    db.flush()
    if parcel.merchant_id is not None:
        from app.services.finance import reserve_subscription_parcel

        reserve_subscription_parcel(db, user, parcel)
    for item in payload.items:
        db.add(ParcelItem(parcel_id=parcel.id, **item.model_dump()))
    if payload.dimensions is not None:
        db.add(ParcelDimensions(parcel_id=parcel.id, **payload.dimensions.model_dump()))
    db.add(
        ParcelLabel(
            parcel_id=parcel.id,
            barcode_value=parcel.tracking_number,
            qr_payload=parcel.tracking_number,
        )
    )
    db.add(
        ParcelEvent(
            client_event_id=uuid4(),
            parcel_id=parcel.id,
            actor_id=user.id,
            station_id=parcel.origin_station_id,
            from_status=None,
            to_status=ParcelStatus.REGISTERED,
            recorded_at=datetime.now(UTC),
        )
    )
    if commit:
        db.commit()
        db.refresh(parcel)
    else:
        db.flush()
    return parcel


def transition_parcel(
    db: Session,
    user: User,
    parcel: Parcel,
    payload: ParcelTransition,
    *,
    commit: bool = True,
    collection_batch_id: UUID | None = None,
    station_session_id: UUID | None = None,
    manifest_id: UUID | None = None,
) -> Parcel:
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    existing = db.scalar(
        select(ParcelEvent).where(ParcelEvent.client_event_id == payload.client_event_id)
    )
    if existing is not None:
        if existing.parcel_id != parcel.id or existing.actor_id != user.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return parcel
    current = ParcelStatus(parcel.status)
    if payload.expected_version != parcel.version:
        raise HTTPException(status_code=409, detail="stale_parcel_version")
    if payload.to_status not in ALLOWED_TRANSITIONS[current]:
        raise HTTPException(status_code=409, detail="invalid_status_transition")
    if payload.station_id is not None:
        ensure_station_scope(user, (payload.station_id,))
    elif user.station_id is not None:
        raise HTTPException(status_code=422, detail="station_id_required")
    previous = current
    parcel.status = payload.to_status.value
    parcel.version += 1
    db.add(
        ParcelEvent(
            client_event_id=payload.client_event_id,
            parcel_id=parcel.id,
            actor_id=user.id,
            station_id=payload.station_id,
            collection_batch_id=collection_batch_id,
            station_session_id=station_session_id,
            manifest_id=manifest_id,
            from_status=previous.value,
            to_status=payload.to_status.value,
            reason=payload.reason,
            recorded_at=datetime.now(UTC),
        )
    )
    try:
        if commit:
            db.commit()
        else:
            db.flush()
    except StaleDataError:
        db.rollback()
        raise HTTPException(status_code=409, detail="stale_parcel_version") from None
    if commit:
        db.refresh(parcel)
    return parcel
