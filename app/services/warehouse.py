from datetime import UTC, datetime
from uuid import UUID, uuid4, uuid5

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.models.identity import Station, User
from app.models.operations import StationSession, StationSessionScan
from app.models.parcel import Parcel, ParcelStatus
from app.models.support import SupportMessage, SupportTicket
from app.models.warehouse import (
    CollectionBatch,
    CollectionBatchItem,
    DispatchContainer,
    ManifestVariance,
    WarehouseManifest,
    WarehouseManifestItem,
    WarehouseScan,
    WarehouseSortScan,
)
from app.schemas.parcels import ParcelTransition
from app.schemas.warehouse import (
    CollectionBatchCreate,
    CollectionScan,
    LocalReceiptScan,
    ManifestAddParcel,
    ManifestCloseReceipt,
    ManifestCreate,
    ManifestDispatch,
    ManifestReceiptScan,
    SortScan,
)
from app.services.parcels import ensure_station_scope, transition_parcel


def _station(db: Session, station_id: UUID) -> Station:
    station = db.get(Station, station_id)
    if station is None or not station.is_active:
        raise HTTPException(status_code=404, detail="station_not_found")
    return station


def _parcel_by_tracking(db: Session, tracking_number: str) -> Parcel:
    parcel = db.scalar(select(Parcel).where(Parcel.tracking_number == tracking_number))
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    return parcel


def _apply_transition(
    db: Session,
    user: User,
    parcel: Parcel,
    *,
    client_event_id: UUID,
    expected_version: int,
    to_status: ParcelStatus,
    station_id: UUID,
    reason: str | None = None,
    collection_batch_id: UUID | None = None,
    station_session_id: UUID | None = None,
    manifest_id: UUID | None = None,
) -> Parcel:
    return transition_parcel(
        db,
        user,
        parcel,
        ParcelTransition(
            client_event_id=client_event_id,
            to_status=to_status,
            expected_version=expected_version,
            station_id=station_id,
            reason=reason,
        ),
        commit=False,
        collection_batch_id=collection_batch_id,
        station_session_id=station_session_id,
        manifest_id=manifest_id,
    )


def create_collection_batch(db: Session, user: User, payload: CollectionBatchCreate):
    station = _station(db, payload.station_id)
    ensure_station_scope(user, (station.id,))
    batch = CollectionBatch(
        code=f"CB-{uuid4().hex[:12].upper()}", station_id=station.id, created_by=user.id
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def scan_collection_batch(
    db: Session, user: User, batch_id: UUID, payload: CollectionScan
) -> Parcel:
    repeated = db.scalar(
        select(CollectionBatchItem).where(
            CollectionBatchItem.client_event_id == payload.client_event_id
        )
    )
    batch = db.get(CollectionBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="collection_batch_not_found")
    ensure_station_scope(user, (batch.station_id,))
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    if repeated is not None:
        if (
            repeated.batch_id != batch.id
            or repeated.parcel_id != parcel.id
            or repeated.actor_id != user.id
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return parcel
    if batch.status != "open":
        raise HTTPException(status_code=409, detail="collection_batch_closed")
    if parcel.origin_station_id != batch.station_id:
        raise HTTPException(status_code=409, detail="parcel_origin_station_mismatch")
    session = db.scalar(
        select(StationSession).where(StationSession.collection_batch_id == batch.id)
    )
    if session is not None and session.status != "open":
        raise HTTPException(status_code=409, detail="station_session_closed")
    _apply_transition(
        db,
        user,
        parcel,
        client_event_id=payload.client_event_id,
        expected_version=payload.expected_version,
        to_status=ParcelStatus.COLLECTED,
        station_id=batch.station_id,
        collection_batch_id=batch.id,
        station_session_id=session.id if session is not None else None,
    )
    db.add(
        CollectionBatchItem(
            batch_id=batch.id,
            parcel_id=parcel.id,
            client_event_id=payload.client_event_id,
            actor_id=user.id,
        )
    )
    if session is not None:
        db.add(
            StationSessionScan(
                session_id=session.id,
                parcel_id=parcel.id,
                client_event_id=payload.client_event_id,
                actor_id=user.id,
                action="collected",
            )
        )
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="collection_scan_conflict") from None
    db.refresh(parcel)
    return parcel


def close_collection_batch(db: Session, user: User, batch_id: UUID):
    batch = db.get(CollectionBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="collection_batch_not_found")
    ensure_station_scope(user, (batch.station_id,))
    if batch.status == "closed":
        return batch
    batch.status = "closed"
    batch.closed_at = datetime.now(UTC)
    session = db.scalar(
        select(StationSession).where(StationSession.collection_batch_id == batch.id)
    )
    if session is not None and session.status == "open":
        session.status = "closed"
        session.closed_at = batch.closed_at
    db.commit()
    db.refresh(batch)
    return batch


def receive_local_parcel(db: Session, user: User, payload: LocalReceiptScan) -> Parcel:
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    repeated = db.scalar(
        select(WarehouseScan).where(WarehouseScan.client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if repeated.parcel_id != parcel.id or repeated.actor_id != user.id or repeated.manifest_id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return parcel
    station_id = parcel.origin_station_id
    ensure_station_scope(user, (station_id,))
    _apply_transition(
        db,
        user,
        parcel,
        client_event_id=payload.client_event_id,
        expected_version=payload.expected_version,
        to_status=ParcelStatus.AT_ORIGIN_STATION,
        station_id=station_id,
    )
    db.add(
        WarehouseScan(
            client_event_id=payload.client_event_id,
            parcel_id=parcel.id,
            station_id=station_id,
            actor_id=user.id,
            outcome="received",
            condition="normal",
        )
    )
    db.commit()
    db.refresh(parcel)
    return parcel


def sort_parcel(db: Session, user: User, payload: SortScan) -> Parcel:
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    repeated = db.scalar(
        select(WarehouseSortScan).where(
            WarehouseSortScan.client_event_id == payload.client_event_id
        )
    )
    if repeated is not None:
        if repeated.parcel_id != parcel.id or repeated.actor_id != user.id:
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return parcel
    station_id = parcel.origin_station_id
    ensure_station_scope(user, (station_id,))
    _apply_transition(
        db,
        user,
        parcel,
        client_event_id=payload.client_event_id,
        expected_version=payload.expected_version,
        to_status=ParcelStatus.SORTED,
        station_id=station_id,
    )
    db.add(
        WarehouseSortScan(
            client_event_id=payload.client_event_id,
            parcel_id=parcel.id,
            station_id=station_id,
            lane=payload.lane,
            actor_id=user.id,
        )
    )
    db.commit()
    db.refresh(parcel)
    return parcel


def create_manifest(db: Session, user: User, payload: ManifestCreate):
    source = _station(db, payload.source_station_id)
    _station(db, payload.destination_station_id)
    ensure_station_scope(user, (source.id,))
    manifest = WarehouseManifest(
        code=f"WM-{uuid4().hex[:12].upper()}",
        source_station_id=source.id,
        destination_station_id=payload.destination_station_id,
        created_by=user.id,
    )
    db.add(manifest)
    db.commit()
    db.refresh(manifest)
    return manifest


def add_manifest_parcel(db: Session, user: User, manifest_id: UUID, payload: ManifestAddParcel):
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.source_station_id,))
    if manifest.status != "draft":
        raise HTTPException(status_code=409, detail="manifest_not_open")
    if manifest.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_manifest_version")
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    if (
        parcel.status != ParcelStatus.SORTED
        or parcel.origin_station_id != manifest.source_station_id
        or parcel.destination_station_id != manifest.destination_station_id
    ):
        raise HTTPException(status_code=409, detail="parcel_not_eligible_for_manifest")
    manifest.version += 1
    db.add(WarehouseManifestItem(manifest_id=manifest.id, parcel_id=parcel.id))
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="manifest_item_conflict") from None
    db.refresh(manifest)
    return manifest


def dispatch_manifest(db: Session, user: User, manifest_id: UUID, payload: ManifestDispatch):
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.source_station_id,))
    if manifest.status == "dispatched":
        if manifest.dispatch_client_event_id == payload.client_event_id:
            return manifest
        raise HTTPException(status_code=409, detail="manifest_already_dispatched")
    if manifest.status != "draft":
        raise HTTPException(status_code=409, detail="manifest_not_dispatchable")
    if manifest.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_manifest_version")
    items = list(
        db.scalars(
            select(WarehouseManifestItem).where(WarehouseManifestItem.manifest_id == manifest.id)
        )
    )
    if not items:
        raise HTTPException(status_code=409, detail="empty_manifest")
    for item in items:
        parcel = db.get(Parcel, item.parcel_id)
        if parcel is None or parcel.status != ParcelStatus.SORTED:
            raise HTTPException(status_code=409, detail="manifest_parcel_not_sorted")
        _apply_transition(
            db,
            user,
            parcel,
            client_event_id=uuid5(payload.client_event_id, str(parcel.id)),
            expected_version=parcel.version,
            to_status=ParcelStatus.IN_TRANSIT,
            station_id=manifest.source_station_id,
            manifest_id=manifest.id,
        )
    manifest.status = "dispatched"
    manifest.dispatch_client_event_id = payload.client_event_id
    manifest.dispatched_at = datetime.now(UTC)
    manifest.dispatched_by = user.id
    manifest.version += 1
    for container in db.scalars(
        select(DispatchContainer).where(DispatchContainer.manifest_id == manifest.id)
    ):
        container.status = "dispatched"
        container.dispatched_at = manifest.dispatched_at
        container.dispatched_by = user.id
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(status_code=409, detail="stale_manifest_version") from None
    db.refresh(manifest)
    return manifest


def receive_manifest_parcel(
    db: Session, user: User, manifest_id: UUID, payload: ManifestReceiptScan
) -> Parcel:
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.destination_station_id,))
    parcel = _parcel_by_tracking(db, payload.tracking_number)
    repeated = db.scalar(
        select(WarehouseScan).where(WarehouseScan.client_event_id == payload.client_event_id)
    )
    if repeated is not None:
        if (
            repeated.parcel_id != parcel.id
            or repeated.manifest_id != manifest.id
            or repeated.actor_id != user.id
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return parcel
    if manifest.status != "dispatched":
        raise HTTPException(status_code=409, detail="manifest_not_receivable")
    if manifest.version != payload.expected_manifest_version:
        raise HTTPException(status_code=409, detail="stale_manifest_version")
    previous_scan = db.scalar(
        select(WarehouseScan).where(
            WarehouseScan.manifest_id == manifest.id,
            WarehouseScan.parcel_id == parcel.id,
        )
    )
    if previous_scan is not None:
        raise HTTPException(status_code=409, detail="parcel_already_scanned")
    if parcel.destination_station_id != manifest.destination_station_id:
        raise HTTPException(status_code=409, detail="parcel_destination_station_mismatch")
    expected = db.scalar(
        select(WarehouseManifestItem).where(
            WarehouseManifestItem.manifest_id == manifest.id,
            WarehouseManifestItem.parcel_id == parcel.id,
        )
    )
    if parcel.status != ParcelStatus.IN_TRANSIT:
        raise HTTPException(status_code=409, detail="parcel_not_in_transit")
    _apply_transition(
        db,
        user,
        parcel,
        client_event_id=payload.client_event_id,
        expected_version=payload.expected_parcel_version,
        to_status=ParcelStatus.AT_DESTINATION_STATION,
        station_id=manifest.destination_station_id,
        reason="damaged_on_receipt" if payload.condition == "damaged" else None,
        manifest_id=manifest.id,
    )
    manifest.version += 1
    db.add(
        WarehouseScan(
            client_event_id=payload.client_event_id,
            manifest_id=manifest.id,
            parcel_id=parcel.id,
            station_id=manifest.destination_station_id,
            actor_id=user.id,
            outcome="received" if expected is not None else "extra",
            condition=payload.condition,
        )
    )
    try:
        db.commit()
    except (IntegrityError, StaleDataError):
        db.rollback()
        raise HTTPException(status_code=409, detail="manifest_scan_conflict") from None
    db.refresh(parcel)
    return parcel


def close_manifest_receipt(
    db: Session, user: User, manifest_id: UUID, payload: ManifestCloseReceipt
):
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.destination_station_id,))
    if manifest.status == "received":
        return manifest
    if manifest.status != "dispatched":
        raise HTTPException(status_code=409, detail="manifest_not_closeable")
    if manifest.version != payload.expected_version:
        raise HTTPException(status_code=409, detail="stale_manifest_version")
    items = list(
        db.scalars(
            select(WarehouseManifestItem).where(WarehouseManifestItem.manifest_id == manifest.id)
        )
    )
    for item in items:
        scan = db.scalar(
            select(WarehouseScan).where(
                WarehouseScan.manifest_id == manifest.id,
                WarehouseScan.parcel_id == item.parcel_id,
            )
        )
        if scan is None:
            db.add(
                ManifestVariance(manifest_id=manifest.id, parcel_id=item.parcel_id, kind="missing")
            )
    manifest.status = "received"
    manifest.received_at = datetime.now(UTC)
    manifest.received_by = user.id
    manifest.version += 1
    for container in db.scalars(
        select(DispatchContainer).where(DispatchContainer.manifest_id == manifest.id)
    ):
        container.status = "received"
        container.received_at = manifest.received_at
        container.received_by = user.id
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(status_code=409, detail="stale_manifest_version") from None
    db.refresh(manifest)
    return manifest


def summarize_manifest(db: Session, user: User, manifest_id: UUID) -> dict:
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.source_station_id, manifest.destination_station_id))
    items = list(
        db.scalars(
            select(WarehouseManifestItem).where(WarehouseManifestItem.manifest_id == manifest.id)
        )
    )
    scans = list(db.scalars(select(WarehouseScan).where(WarehouseScan.manifest_id == manifest.id)))
    variances = list(
        db.scalars(select(ManifestVariance).where(ManifestVariance.manifest_id == manifest.id))
    )
    expected_ids = {item.parcel_id for item in items}
    scanned_ids = {scan.parcel_id for scan in scans}
    missing_ids = {v.parcel_id for v in variances if v.kind == "missing"}
    extra_ids = {s.parcel_id for s in scans if s.outcome == "extra"}
    damaged_ids = {s.parcel_id for s in scans if s.condition == "damaged"}
    return {
        "id": manifest.id,
        "code": manifest.code,
        "source_station_id": manifest.source_station_id,
        "destination_station_id": manifest.destination_station_id,
        "status": manifest.status,
        "version": manifest.version,
        "created_at": manifest.created_at,
        "dispatched_at": manifest.dispatched_at,
        "dispatched_by": manifest.dispatched_by,
        "received_at": manifest.received_at,
        "received_by": manifest.received_by,
        "variance_ticket_id": manifest.variance_ticket_id,
        "expected_tracking_numbers": sorted(
            db.get(Parcel, parcel_id).tracking_number for parcel_id in expected_ids
        ),
        "received_tracking_numbers": sorted(
            db.get(Parcel, parcel_id).tracking_number for parcel_id in scanned_ids & expected_ids
        ),
        "missing_tracking_numbers": sorted(
            db.get(Parcel, parcel_id).tracking_number for parcel_id in missing_ids
        ),
        "extra_tracking_numbers": sorted(
            db.get(Parcel, parcel_id).tracking_number for parcel_id in extra_ids
        ),
        "damaged_tracking_numbers": sorted(
            db.get(Parcel, parcel_id).tracking_number for parcel_id in damaged_ids
        ),
    }


def escalate_manifest_variances(db: Session, user: User, manifest_id: UUID) -> SupportTicket:
    """Create an urgent manager-queue ticket for recorded operational variances only."""
    manifest = db.get(WarehouseManifest, manifest_id)
    if manifest is None:
        raise HTTPException(status_code=404, detail="manifest_not_found")
    ensure_station_scope(user, (manifest.source_station_id, manifest.destination_station_id))
    if manifest.variance_ticket_id is not None:
        ticket = db.get(SupportTicket, manifest.variance_ticket_id)
        if ticket is not None:
            return ticket

    variances = list(
        db.scalars(select(ManifestVariance).where(ManifestVariance.manifest_id == manifest_id))
    )
    scans = list(db.scalars(select(WarehouseScan).where(WarehouseScan.manifest_id == manifest_id)))
    lines = [f"{v.kind}: {db.get(Parcel, v.parcel_id).tracking_number}" for v in variances]
    lines.extend(
        f"damaged: {db.get(Parcel, scan.parcel_id).tracking_number}"
        for scan in scans
        if scan.condition == "damaged"
    )
    if not lines:
        raise HTTPException(status_code=409, detail="manifest_has_no_variances")

    ticket = SupportTicket(
        requester_id=user.id,
        subject=f"Warehouse variance: {manifest.code}"[:160],
        priority="urgent",
        status="open",
        escalated_at=datetime.now(UTC),
    )
    ticket.messages.append(
        SupportMessage(
            author_id=user.id,
            body=(
                f"Manifest {manifest.code} variance escalation. Source station "
                f"{manifest.source_station_id}; destination station "
                f"{manifest.destination_station_id}.\n"
                "Recorded items:\n- " + "\n- ".join(sorted(set(lines)))
                + "\nOperational follow-up only; no financial adjustment is authorized."
            )[:5000],
        )
    )
    db.add(ticket)
    db.flush()
    manifest.variance_ticket_id = ticket.id
    db.commit()
    db.refresh(ticket)
    return ticket
