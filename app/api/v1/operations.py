from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.identity import User
from app.models.parcel import Parcel, ParcelStatus
from app.schemas.operations import (
    RecipientPickupQRScan,
    StationSessionCreate,
    StationSessionEligibleParcelPage,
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
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    session, created = create_station_session(db, user, payload)
    if not created:
        response.status_code = status.HTTP_200_OK
    return session


@router.get("/{session_id}", response_model=StationSessionRead)
def get_station_session(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return read_station_session(db, user, session_id)


@router.get("/{session_id}/eligible-parcels", response_model=StationSessionEligibleParcelPage)
def list_eligible_session_parcels(
    session_id: UUID,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Return only tracking codes and versions for parcels eligible for this open session."""
    session = read_station_session(db, user, session_id)
    if session.status != "open":
        raise HTTPException(status_code=409, detail="station_session_closed")
    expected = (
        ParcelStatus.REGISTERED
        if session.kind == "collection"
        else ParcelStatus.AT_DESTINATION_STATION
    )
    predicates = [Parcel.status == expected]
    if session.kind == "collection":
        predicates.append(Parcel.origin_station_id == session.station_id)
    else:
        predicates.append(Parcel.destination_station_id == session.station_id)
    total = db.scalar(select(func.count(Parcel.id)).where(*predicates)) or 0
    rows = db.execute(
        select(Parcel.tracking_number, Parcel.version)
        .where(*predicates)
        .order_by(Parcel.created_at, Parcel.tracking_number)
        .offset(offset)
        .limit(limit)
    )
    return {
        "items": [{"tracking_number": tracking, "version": version} for tracking, version in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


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
