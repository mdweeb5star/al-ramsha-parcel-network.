from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import User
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
    SortScan,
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
    receive_local_parcel,
    receive_manifest_parcel,
    scan_collection_batch,
    sort_parcel,
    summarize_manifest,
)

router = APIRouter(prefix="/warehouse", tags=["warehouse", "manifests"])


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
