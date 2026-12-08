from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.identity import Station, User
from app.models.parcel import Parcel, ParcelStatus
from app.models.warehouse import (
    DispatchContainer,
    DispatchContainerItem,
    WarehouseManifest,
    WarehouseManifestItem,
)
from app.schemas.warehouse import ContainerAttach, DispatchContainerCreate, DispatchContainerScan
from app.services.parcels import ensure_station_scope


def create_container(db: Session, user: User, payload: DispatchContainerCreate):
    for station_id in (payload.source_station_id, payload.destination_station_id):
        station = db.get(Station, station_id)
        if station is None or not station.is_active:
            raise HTTPException(status_code=404, detail="station_not_found")
    ensure_station_scope(user, (payload.source_station_id,))
    container = DispatchContainer(
        code=f"CT-{uuid4().hex[:12].upper()}",
        container_type=payload.container_type,
        source_station_id=payload.source_station_id,
        destination_station_id=payload.destination_station_id,
        created_by=user.id,
    )
    db.add(container)
    db.commit()
    db.refresh(container)
    return container


def read_container(db: Session, user: User, container_id: UUID) -> dict:
    container = db.get(DispatchContainer, container_id)
    if container is None:
        raise HTTPException(status_code=404, detail="dispatch_container_not_found")
    ensure_station_scope(user, (container.source_station_id, container.destination_station_id))
    tracking_numbers = list(
        db.scalars(
            select(Parcel.tracking_number)
            .join(DispatchContainerItem, DispatchContainerItem.parcel_id == Parcel.id)
            .where(DispatchContainerItem.container_id == container.id)
            .order_by(Parcel.tracking_number)
        )
    )
    result = {
        column.name: getattr(container, column.name) for column in container.__table__.columns
    }
    result["parcel_tracking_numbers"] = tracking_numbers
    return result


def add_container_parcel(
    db: Session, user: User, container_id: UUID, payload: DispatchContainerScan
):
    container = db.get(DispatchContainer, container_id)
    if container is None:
        raise HTTPException(status_code=404, detail="dispatch_container_not_found")
    ensure_station_scope(user, (container.source_station_id,))
    parcel = db.scalar(
        select(Parcel).where(Parcel.tracking_number == payload.tracking_number).with_for_update()
    )
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    repeated = db.scalar(
        select(DispatchContainerItem).where(
            DispatchContainerItem.client_event_id == payload.client_event_id
        )
    )
    if repeated is not None:
        if (
            repeated.container_id != container.id
            or repeated.parcel_id != parcel.id
            or repeated.actor_id != user.id
        ):
            raise HTTPException(status_code=409, detail="event_id_conflict")
        return container
    if container.status != "open":
        raise HTTPException(status_code=409, detail="dispatch_container_not_open")
    if (
        parcel.status != ParcelStatus.SORTED
        or parcel.origin_station_id != container.source_station_id
        or parcel.destination_station_id != container.destination_station_id
    ):
        raise HTTPException(status_code=409, detail="parcel_not_eligible_for_container")
    active_assignment = db.scalar(
        select(DispatchContainerItem)
        .join(DispatchContainer, DispatchContainer.id == DispatchContainerItem.container_id)
        .where(
            DispatchContainerItem.parcel_id == parcel.id,
            DispatchContainer.status.in_(("open", "sealed")),
        )
    )
    if active_assignment is not None:
        raise HTTPException(status_code=409, detail="parcel_already_in_active_container")
    db.add(
        DispatchContainerItem(
            container_id=container.id,
            parcel_id=parcel.id,
            client_event_id=payload.client_event_id,
            actor_id=user.id,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="container_scan_conflict") from None
    db.refresh(container)
    return container


def seal_container(db: Session, user: User, container_id: UUID):
    container = db.scalar(
        select(DispatchContainer).where(DispatchContainer.id == container_id).with_for_update()
    )
    if container is None:
        raise HTTPException(status_code=404, detail="dispatch_container_not_found")
    ensure_station_scope(user, (container.source_station_id,))
    if container.status == "sealed":
        return container
    if container.status != "open":
        raise HTTPException(status_code=409, detail="dispatch_container_not_open")
    if not db.scalar(
        select(DispatchContainerItem.id).where(DispatchContainerItem.container_id == container.id)
    ):
        raise HTTPException(status_code=409, detail="empty_container_cannot_be_sealed")
    container.status = "sealed"
    container.sealed_at = datetime.now(UTC)
    container.sealed_by = user.id
    db.commit()
    db.refresh(container)
    return container


def attach_container_to_manifest(
    db: Session,
    user: User,
    manifest_id: UUID,
    container_id: UUID,
    payload: ContainerAttach,
):
    manifest = db.scalar(
        select(WarehouseManifest).where(WarehouseManifest.id == manifest_id).with_for_update()
    )
    container = db.scalar(
        select(DispatchContainer).where(DispatchContainer.id == container_id).with_for_update()
    )
    if manifest is None or container is None:
        raise HTTPException(status_code=404, detail="manifest_or_container_not_found")
    ensure_station_scope(user, (manifest.source_station_id,))
    if container.manifest_id == manifest.id:
        return manifest
    if manifest.status != "draft" or container.status != "sealed":
        raise HTTPException(status_code=409, detail="manifest_or_container_not_attachable")
    if manifest.version != payload.expected_manifest_version:
        raise HTTPException(status_code=409, detail="stale_manifest_version")
    if (
        manifest.source_station_id != container.source_station_id
        or manifest.destination_station_id != container.destination_station_id
    ):
        raise HTTPException(status_code=409, detail="container_manifest_route_mismatch")
    if container.manifest_id is not None:
        raise HTTPException(status_code=409, detail="container_already_assigned_to_manifest")
    items = list(
        db.scalars(
            select(DispatchContainerItem).where(DispatchContainerItem.container_id == container.id)
        )
    )
    if not items:
        raise HTTPException(status_code=409, detail="empty_container_not_attachable")
    for item in items:
        parcel = db.get(Parcel, item.parcel_id)
        if parcel is None or parcel.status != ParcelStatus.SORTED:
            raise HTTPException(status_code=409, detail="container_parcel_not_sorted")
        db.add(WarehouseManifestItem(manifest_id=manifest.id, parcel_id=parcel.id))
    container.manifest_id = manifest.id
    manifest.version += 1
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="container_manifest_conflict") from None
    db.refresh(manifest)
    return manifest
