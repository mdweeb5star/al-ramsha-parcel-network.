from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import Station, User
from app.models.network import ServiceZone
from app.models.parcel import Parcel, ParcelStatus
from app.models.warehouse import WarehouseManifest
from app.schemas.parcels import ParcelRead
from app.schemas.warehouse import (
    CollectionBatchCreate,
    CollectionBatchRead,
    CollectionScan,
    ContainerAttach,
    DispatchContainerCreate,
    DispatchContainerRead,
    DispatchContainerScan,
    LocalReceiptScan,
    ManifestAddParcel,
    ManifestCloseReceipt,
    ManifestCreate,
    ManifestDispatch,
    ManifestRead,
    ManifestReceiptScan,
    ManifestSummary,
    ManifestVarianceEscalationRead,
    SortScan,
    WarehouseInventoryPage,
)
from app.services.containers import (
    add_container_parcel,
    attach_container_to_manifest,
    create_container,
    read_container,
    seal_container,
)
from app.services.warehouse import (
    add_manifest_parcel,
    close_collection_batch,
    close_manifest_receipt,
    create_collection_batch,
    create_manifest,
    dispatch_manifest,
    escalate_manifest_variances,
    receive_local_parcel,
    receive_manifest_parcel,
    scan_collection_batch,
    sort_parcel,
    summarize_manifest,
)

router = APIRouter(prefix="/warehouse", tags=["warehouse", "manifests"])

_ORIGIN_INVENTORY_STATUSES = (ParcelStatus.AT_ORIGIN_STATION.value, ParcelStatus.SORTED.value)
_DESTINATION_INVENTORY_STATUSES = (
    ParcelStatus.AT_DESTINATION_STATION.value,
    ParcelStatus.READY_FOR_COLLECTION.value,
)
_INVENTORY_STATUSES = _ORIGIN_INVENTORY_STATUSES + _DESTINATION_INVENTORY_STATUSES


@router.post(
    "/collection-batches", response_model=CollectionBatchRead, status_code=status.HTTP_201_CREATED
)
def open_collection_batch(
    payload: CollectionBatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("collection.manage")),
):
    return create_collection_batch(db, user, payload)


@router.post("/collection-batches/{batch_id}/scans", response_model=ParcelRead)
def collect_parcel(
    batch_id: UUID,
    payload: CollectionScan,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("collection.manage")),
):
    return scan_collection_batch(db, user, batch_id, payload)


@router.post("/collection-batches/{batch_id}/close", response_model=CollectionBatchRead)
def finish_collection_batch(
    batch_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("collection.manage")),
):
    return close_collection_batch(db, user, batch_id)


@router.post("/local-receipts", response_model=ParcelRead)
def receive_collected_parcel(
    payload: LocalReceiptScan,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("warehouse.receive")),
):
    return receive_local_parcel(db, user, payload)


@router.post("/sort-scans", response_model=ParcelRead)
def sort_warehouse_parcel(
    payload: SortScan,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("warehouse.sort")),
):
    return sort_parcel(db, user, payload)


@router.post("/manifests", response_model=ManifestRead, status_code=status.HTTP_201_CREATED)
def open_manifest(
    payload: ManifestCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    return create_manifest(db, user, payload)


@router.post("/manifests/{manifest_id}/parcels", response_model=ManifestRead)
def add_parcel_to_manifest(
    manifest_id: UUID,
    payload: ManifestAddParcel,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    return add_manifest_parcel(db, user, manifest_id, payload)


@router.post("/manifests/{manifest_id}/dispatch", response_model=ManifestRead)
def dispatch_warehouse_manifest(
    manifest_id: UUID,
    payload: ManifestDispatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    return dispatch_manifest(db, user, manifest_id, payload)


@router.post("/manifests/{manifest_id}/receipts", response_model=ParcelRead)
def scan_manifest_receipt(
    manifest_id: UUID,
    payload: ManifestReceiptScan,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("warehouse.receive")),
):
    return receive_manifest_parcel(db, user, manifest_id, payload)


@router.post("/manifests/{manifest_id}/close-receipt", response_model=ManifestRead)
def close_warehouse_receipt(
    manifest_id: UUID,
    payload: ManifestCloseReceipt,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("warehouse.receive")),
):
    return close_manifest_receipt(db, user, manifest_id, payload)


@router.get("/manifests/{manifest_id}", response_model=ManifestSummary)
def read_manifest(
    manifest_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.read")),
):
    return summarize_manifest(db, user, manifest_id)


@router.post(
    "/manifests/{manifest_id}/escalate-variances",
    response_model=ManifestVarianceEscalationRead,
    status_code=status.HTTP_201_CREATED,
)
def escalate_warehouse_variances(
    manifest_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    ticket = escalate_manifest_variances(db, user, manifest_id)
    manifest = db.get(WarehouseManifest, manifest_id)
    return {
        "manifest_id": manifest.id,
        "ticket_id": ticket.id,
        "status": ticket.status,
        "priority": ticket.priority,
        "created_at": ticket.created_at,
    }


@router.post(
    "/containers", response_model=DispatchContainerRead, status_code=status.HTTP_201_CREATED
)
def open_dispatch_container(
    payload: DispatchContainerCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    container = create_container(db, user, payload)
    return read_container(db, user, container.id)


@router.get("/containers/{container_id}", response_model=DispatchContainerRead)
def get_dispatch_container(
    container_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.read")),
):
    return read_container(db, user, container_id)


@router.get("/inventory", response_model=WarehouseInventoryPage)
def read_warehouse_inventory(
    station_id: UUID | None = None,
    destination_zone_id: UUID | None = None,
    parcel_status: str | None = Query(default=None, alias="status", max_length=40),
    tracking_number: str | None = Query(default=None, min_length=1, max_length=64),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("warehouse.inventory.read")),
):
    """List parcels physically held at stations, without exposing customer contact data."""
    if parcel_status is not None and parcel_status not in _INVENTORY_STATUSES:
        raise HTTPException(422, "inventory_status_not_supported")

    permission_keys = {permission.key for role in user.roles for permission in role.permissions}
    if user.station_id is not None:
        if station_id is not None and station_id != user.station_id:
            raise HTTPException(404, "station_not_found")
        station_id = user.station_id
    elif "warehouse.inventory.network.read" not in permission_keys:
        raise HTTPException(403, "station_assignment_required")
    elif station_id is not None and db.get(Station, station_id) is None:
        raise HTTPException(404, "station_not_found")

    current_station_id = case(
        (Parcel.status.in_(_ORIGIN_INVENTORY_STATUSES), Parcel.origin_station_id),
        else_=Parcel.destination_station_id,
    )
    predicates = [Parcel.status.in_(_INVENTORY_STATUSES)]
    if station_id is not None:
        predicates.append(current_station_id == station_id)
    if parcel_status is not None:
        predicates.append(Parcel.status == parcel_status)
    if destination_zone_id is not None:
        predicates.append(Parcel.destination_zone_id == destination_zone_id)
    if tracking_number is not None:
        predicates.append(Parcel.tracking_number.ilike(f"%{tracking_number.strip()}%"))

    total = db.scalar(select(func.count(Parcel.id)).where(*predicates)) or 0
    status_counts = db.execute(
        select(Parcel.status, func.count(Parcel.id))
        .where(*predicates)
        .group_by(Parcel.status)
        .order_by(Parcel.status)
    ).all()
    rows = db.execute(
        select(Parcel, Station, ServiceZone)
        .join(Station, current_station_id == Station.id)
        .outerjoin(ServiceZone, ServiceZone.id == Parcel.destination_zone_id)
        .where(*predicates)
        .order_by(ServiceZone.code.nulls_last(), Parcel.created_at, Parcel.tracking_number)
        .offset(offset)
        .limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": parcel.id,
                "tracking_number": parcel.tracking_number,
                "status": parcel.status,
                "version": parcel.version,
                "station_id": station.id,
                "station_code": station.code,
                "station_name": station.name,
                "destination_zone_code": zone.code if zone else None,
                "destination_zone_name_en": zone.name_en if zone else None,
                "destination_zone_name_ar": zone.name_ar if zone else None,
                "updated_at": parcel.updated_at,
            }
            for parcel, station, zone in rows
        ],
        "total": total,
        "offset": offset,
        "limit": limit,
        "status_counts": [{"status": key, "count": count} for key, count in status_counts],
    }


@router.post("/containers/{container_id}/parcels", response_model=DispatchContainerRead)
def scan_dispatch_container_parcel(
    container_id: UUID,
    payload: DispatchContainerScan,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    add_container_parcel(db, user, container_id, payload)
    return read_container(db, user, container_id)


@router.post("/containers/{container_id}/seal", response_model=DispatchContainerRead)
def seal_dispatch_container(
    container_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    seal_container(db, user, container_id)
    return read_container(db, user, container_id)


@router.post("/manifests/{manifest_id}/containers/{container_id}", response_model=ManifestRead)
def add_container_to_manifest(
    manifest_id: UUID,
    container_id: UUID,
    payload: ContainerAttach,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("manifest.manage")),
):
    return attach_container_to_manifest(db, user, manifest_id, container_id, payload)
