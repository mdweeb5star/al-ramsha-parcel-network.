import hashlib
import hmac
import secrets
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.models.identity import Station, User
from app.models.network import MobileStationProfile, StationSchedule, merchant_users
from app.models.operations import StationSession, StationSessionScan
from app.models.parcel import CustomerPickupQRProof, Parcel, ParcelStatus
from app.models.warehouse import CollectionBatch, CollectionBatchItem
from app.schemas.operations import (
    RecipientPickupQRScan,
    StationSessionCreate,
)
from app.schemas.operations import (
    StationSessionScan as ScanPayload,
)
from app.schemas.parcels import ParcelTransition
from app.services.parcels import ensure_station_scope, transition_parcel


def _permissions(user: User) -> set[str]:
    return {permission.key for role in user.roles for permission in role.permissions}


def _required_permission(kind: str) -> str:
    if kind == "collection":
        return "collection.manage"
    if kind == "distribution":
        return "delivery.operate"
    raise HTTPException(status_code=422, detail="invalid_station_service_type")


def _authorize(user: User, kind: str) -> None:
    if _required_permission(kind) not in _permissions(user):
        raise HTTPException(status_code=403, detail="permission_denied")


def create_station_session(
    db: Session, user: User, payload: StationSessionCreate
) -> tuple[StationSession, bool]:
    schedule = db.get(StationSchedule, payload.schedule_id)
    if schedule is None or not schedule.is_active:
        raise HTTPException(status_code=404, detail="active_station_schedule_not_found")
    station = db.get(Station, schedule.station_id)
    profile = db.get(MobileStationProfile, schedule.station_id)
    if station is None or not station.is_active or profile is None or not profile.is_active:
        raise HTTPException(status_code=404, detail="active_mobile_station_not_found")
    kind = schedule.service_type
    _authorize(user, kind)
    if payload.service_date.weekday() != schedule.weekday:
        raise HTTPException(status_code=422, detail="service_date_does_not_match_schedule")
    if schedule.effective_from and payload.service_date < schedule.effective_from:
        raise HTTPException(status_code=422, detail="service_date_before_schedule_effective_date")
    if schedule.effective_to and payload.service_date > schedule.effective_to:
        raise HTTPException(status_code=422, detail="service_date_after_schedule_effective_date")
    ensure_station_scope(user, (schedule.station_id,))
    session = StationSession(
        code=f"SS-{uuid4().hex[:12].upper()}",
        station_id=schedule.station_id,
        schedule_id=schedule.id,
        service_date=payload.service_date,
        kind=kind,
        created_by=user.id,
    )
    db.add(session)
    try:
        db.flush()
        if kind == "collection":
            batch = CollectionBatch(
                code=f"CB-{uuid4().hex[:12].upper()}",
                station_id=schedule.station_id,
                created_by=user.id,
            )
            db.add(batch)
            db.flush()
            session.collection_batch_id = batch.id
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(StationSession).where(
                StationSession.schedule_id == schedule.id,
                StationSession.service_date == payload.service_date,
                StationSession.kind == kind,
            )
        )
        if existing is None:
            raise HTTPException(status_code=409, detail="station_session_already_exists") from None
        if existing.status != "open":
            raise HTTPException(status_code=409, detail="station_session_already_closed") from None
        return existing, False
    db.refresh(session)
    return session, True


def scan_station_session(db: Session, user: User, session_id: UUID, payload: ScanPayload) -> dict:
    session = db.get(StationSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="station_session_not_found")
    _authorize(user, session.kind)
    ensure_station_scope(user, (session.station_id,))
    parcel = db.scalar(select(Parcel).where(Parcel.tracking_number == payload.tracking_number))
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    repeated = db.scalar(
        select(StationSessionScan).where(
            StationSessionScan.client_event_id == payload.client_event_id
        )
    )
    if repeated is not None:
        if (
            repeated.session_id != session.id
            or repeated.parcel_id != parcel.id
            or repeated.actor_id != user.id
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return _scan_result(session, parcel, repeated.action)
    if session.status != "open":
        raise HTTPException(status_code=409, detail="station_session_closed")

    if session.kind == "collection":
        if parcel.origin_station_id != session.station_id:
            raise HTTPException(status_code=409, detail="parcel_origin_station_mismatch")
        expected = ParcelStatus.REGISTERED
        target = ParcelStatus.COLLECTED
        action = "collected"
    else:
        if parcel.destination_station_id != session.station_id:
            raise HTTPException(status_code=409, detail="parcel_destination_station_mismatch")
        expected = ParcelStatus.AT_DESTINATION_STATION
        target = ParcelStatus.READY_FOR_COLLECTION
        action = "marked_ready"

    if parcel.status != expected:
        raise HTTPException(status_code=409, detail="parcel_not_eligible_for_session")
    try:
        transition_parcel(
            db,
            user,
            parcel,
            ParcelTransition(
                client_event_id=payload.client_event_id,
                to_status=target,
                expected_version=payload.expected_version,
                station_id=session.station_id,
            ),
            commit=False,
            collection_batch_id=session.collection_batch_id,
            station_session_id=session.id,
        )
    except HTTPException:
        db.rollback()
        raise
    db.add(
        StationSessionScan(
            session_id=session.id,
            parcel_id=parcel.id,
            client_event_id=payload.client_event_id,
            actor_id=user.id,
            action=action,
        )
    )
    if session.kind == "collection" and session.collection_batch_id is not None:
        batch = db.get(CollectionBatch, session.collection_batch_id)
        if batch is None or batch.status != "open":
            db.rollback()
            raise HTTPException(status_code=409, detail="collection_batch_not_open")
        db.add(
            CollectionBatchItem(
                batch_id=batch.id,
                parcel_id=parcel.id,
                client_event_id=payload.client_event_id,
                actor_id=user.id,
            )
        )
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="station_session_scan_conflict") from None
    db.refresh(parcel)
    return _scan_result(session, parcel, action)


def close_station_session(db: Session, user: User, session_id: UUID) -> StationSession:
    session = db.get(StationSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="station_session_not_found")
    _authorize(user, session.kind)
    ensure_station_scope(user, (session.station_id,))
    if session.status == "closed":
        return session
    session.status = "closed"
    session.closed_at = datetime.now(UTC)
    if session.collection_batch_id is not None:
        batch = db.get(CollectionBatch, session.collection_batch_id)
        if batch is not None and batch.status == "open":
            batch.status = "closed"
            batch.closed_at = session.closed_at
    db.commit()
    db.refresh(session)
    return session


def read_station_session(db: Session, user: User, session_id: UUID) -> StationSession:
    session = db.get(StationSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="station_session_not_found")
    _authorize(user, session.kind)
    ensure_station_scope(user, (session.station_id,))
    return session


def issue_recipient_pickup_qr(db: Session, user: User, parcel_id: UUID) -> dict:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    permission_keys = _permissions(user)
    if not {"parcel.create", "merchant.manage"}.intersection(permission_keys):
        raise HTTPException(status_code=403, detail="permission_denied")
    if parcel.merchant_id is not None and "merchant.manage" not in permission_keys:
        membership = db.execute(
            select(merchant_users.c.user_id).where(
                merchant_users.c.merchant_id == parcel.merchant_id,
                merchant_users.c.user_id == user.id,
            )
        ).first()
        if membership is None:
            raise HTTPException(status_code=404, detail="parcel_not_found")
    if parcel.status in {
        ParcelStatus.COLLECTED_BY_RECIPIENT,
        ParcelStatus.DELIVERED,
        ParcelStatus.CANCELLED,
        ParcelStatus.RETURN_IN_TRANSIT,
        ParcelStatus.RETURNED_TO_SENDER,
    }:
        raise HTTPException(status_code=409, detail="pickup_qr_not_issuable")
    proof = db.get(CustomerPickupQRProof, parcel.id)
    if proof is not None and proof.consumed_at is not None:
        raise HTTPException(status_code=409, detail="pickup_qr_already_consumed")
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(UTC)
    if proof is None:
        proof = CustomerPickupQRProof(parcel_id=parcel.id, token_digest=digest)
        db.add(proof)
    else:
        proof.token_digest = digest
        proof.generated_at = now
    db.commit()
    db.refresh(proof)
    return {
        "tracking_number": parcel.tracking_number,
        "qr_payload": token,
        "generated_at": proof.generated_at,
    }


def collect_recipient_parcel_by_qr(
    db: Session, user: User, session_id: UUID, payload: RecipientPickupQRScan
) -> dict:
    session = db.get(StationSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="station_session_not_found")
    if session.kind != "distribution":
        raise HTTPException(status_code=409, detail="distribution_session_required")
    _authorize(user, session.kind)
    ensure_station_scope(user, (session.station_id,))
    parcel = db.scalar(
        select(Parcel).where(Parcel.tracking_number == payload.tracking_number).with_for_update()
    )
    if parcel is None or parcel.destination_station_id != session.station_id:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    proof = db.get(CustomerPickupQRProof, parcel.id)
    if proof is None:
        raise HTTPException(status_code=409, detail="pickup_qr_not_issued")
    if proof.consumed_at is not None:
        if (
            proof.consumed_event_id == payload.client_event_id
            and proof.consumed_by == user.id
            and proof.consumed_session_id == session.id
        ):
            return _scan_result(session, parcel, "recipient_collected")
        raise HTTPException(status_code=409, detail="pickup_qr_already_consumed")
    if session.status != "open":
        raise HTTPException(status_code=409, detail="station_session_closed")
    digest = hashlib.sha256(payload.qr_payload.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(digest, proof.token_digest):
        raise HTTPException(status_code=422, detail="invalid_pickup_qr")
    if parcel.status != ParcelStatus.READY_FOR_COLLECTION:
        raise HTTPException(status_code=409, detail="parcel_not_ready_for_customer_pickup")
    try:
        transition_parcel(
            db,
            user,
            parcel,
            ParcelTransition(
                client_event_id=payload.client_event_id,
                to_status=ParcelStatus.COLLECTED_BY_RECIPIENT,
                expected_version=payload.expected_version,
                station_id=session.station_id,
            ),
            commit=False,
            station_session_id=session.id,
        )
    except HTTPException:
        db.rollback()
        raise
    proof.consumed_at = datetime.now(UTC)
    proof.consumed_by = user.id
    proof.consumed_session_id = session.id
    proof.consumed_event_id = payload.client_event_id
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="pickup_qr_scan_conflict") from None
    db.refresh(parcel)
    return _scan_result(session, parcel, "recipient_collected")


def _scan_result(session: StationSession, parcel: Parcel, action: str) -> dict:
    return {
        "session_id": session.id,
        "parcel_id": parcel.id,
        "tracking_number": parcel.tracking_number,
        "action": action,
        "parcel_status": parcel.status,
        "parcel_version": parcel.version,
    }
