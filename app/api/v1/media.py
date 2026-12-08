from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.identity import User
from app.models.parcel import Parcel
from app.schemas.media import ParcelMediaRead
from app.services.media import get_parcel_media, list_parcel_media, store_parcel_media

router = APIRouter(tags=["parcel evidence"])


@router.post(
    "/parcels/{parcel_id}/media",
    response_model=ParcelMediaRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_parcel_media(
    parcel_id: UUID,
    upload: UploadFile = File(),
    kind: Literal[
        "parcel_photo", "damage_evidence", "handover_evidence", "exception_evidence"
    ] = Form(default="parcel_photo"),
    description: str | None = Form(default=None, max_length=500),
    parcel_event_id: UUID | None = Form(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.media.upload")),
):
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    content = await upload.read(get_settings().media_max_bytes + 1)
    return store_parcel_media(
        db,
        user,
        parcel,
        content=content,
        declared_content_type=upload.content_type,
        kind=kind,
        description=description,
        parcel_event_id=parcel_event_id,
    )


@router.get("/parcels/{parcel_id}/media", response_model=list[ParcelMediaRead])
def list_media(
    parcel_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    return list_parcel_media(db, user, parcel_id)


@router.get("/parcels/{parcel_id}/media/{media_id}/content")
def download_parcel_media(
    parcel_id: UUID,
    media_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("parcel.read")),
):
    _, media, path = get_parcel_media(db, user, parcel_id, media_id)
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=f"{media.id}.download",
        headers={"X-Content-Type-Options": "nosniff"},
    )
