from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.identity import User
from app.schemas.operations import (
    RecipientPickupQRScan,
    StationSessionCreate,
    StationSessionRead,
    StationSessionScanRead,
)
from app.schemas.operations import (
    StationSessionScan as ScanPayload,
)
from app.services.operations import (
    close_station_session,
    collect_recipient_parcel_by_qr,
    create_station_session,
    read_station_session,
    scan_station_session,
)

router = APIRouter(prefix="/station-sessions", tags=["station operations"])


@router.post("", response_model=StationSessionRead, status_code=status.HTTP_201_CREATED)
def open_station_session(
    payload: StationSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return create_station_session(db, user, payload)


@router.get("/{session_id}", response_model=StationSessionRead)
def get_station_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return read_station_session(db, user, session_id)


@router.post("/{session_id}/scans", response_model=StationSessionScanRead)
def scan_session_parcel(
    session_id: UUID,
    payload: ScanPayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return scan_station_session(db, user, session_id, payload)


@router.post("/{session_id}/pickup-scans", response_model=StationSessionScanRead)
def confirm_recipient_pickup(
    session_id: UUID,
    payload: RecipientPickupQRScan,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return collect_recipient_parcel_by_qr(db, user, session_id, payload)


@router.post("/{session_id}/close", response_model=StationSessionRead)
def finish_station_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return close_station_session(db, user, session_id)
