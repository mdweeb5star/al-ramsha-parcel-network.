import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.identity import User
from app.models.network import merchant_users
from app.models.parcel import Parcel, ParcelEvent, ParcelMedia
from app.services.parcels import ensure_station_scope

_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def ensure_parcel_media_scope(db: Session, user: User, parcel: Parcel) -> None:
    ensure_station_scope(user, (parcel.origin_station_id, parcel.destination_station_id))
    permission_keys = {permission.key for role in user.roles for permission in role.permissions}
    if parcel.merchant_id is not None and "merchant.manage" not in permission_keys:
        membership = db.execute(
            select(merchant_users.c.user_id).where(
                merchant_users.c.merchant_id == parcel.merchant_id,
                merchant_users.c.user_id == user.id,
            )
        ).first()
        if membership is None:
            raise HTTPException(status_code=404, detail="parcel_not_found")


def store_parcel_media(
    db: Session,
    user: User,
    parcel: Parcel,
    *,
    content: bytes,
    declared_content_type: str | None,
    kind: str,
    description: str | None,
    parcel_event_id: UUID | None,
) -> ParcelMedia:
    settings = get_settings()
    ensure_parcel_media_scope(db, user, parcel)
    if not content:
        raise HTTPException(status_code=422, detail="empty_media_file")
    if settings.media_max_bytes < 1 or len(content) > settings.media_max_bytes:
        raise HTTPException(status_code=413, detail="media_file_too_large")
    content_type = _detect_image_type(content)
    if content_type is None:
        raise HTTPException(status_code=415, detail="unsupported_or_invalid_image")
    if declared_content_type and declared_content_type not in {
        content_type,
        "application/octet-stream",
    }:
        raise HTTPException(status_code=415, detail="image_content_type_mismatch")
    if parcel_event_id is not None:
        event = db.get(ParcelEvent, parcel_event_id)
        if event is None or event.parcel_id != parcel.id:
            raise HTTPException(status_code=422, detail="parcel_event_not_found")

    extension = _IMAGE_TYPES[content_type]
    storage_key = f"{parcel.id}/{uuid4().hex}{extension}"
    root = Path(settings.media_storage_dir).resolve()
    destination = (root / storage_key).resolve()
    if not destination.is_relative_to(root):
        raise HTTPException(status_code=400, detail="invalid_media_storage_key")
    media = ParcelMedia(
        parcel_id=parcel.id,
        parcel_event_id=parcel_event_id,
        storage_key=storage_key,
        kind=kind,
        content_type=content_type,
        sha256=hashlib.sha256(content).hexdigest(),
        byte_size=len(content),
        description=description,
        uploaded_by=user.id,
    )
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as media_file:
            media_file.write(content)
        db.add(media)
        db.commit()
        db.refresh(media)
    except (IntegrityError, OSError):
        db.rollback()
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=503, detail="media_storage_or_record_write_failed"
        ) from None
    return media


def list_parcel_media(db: Session, user: User, parcel_id: UUID) -> list[ParcelMedia]:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=404, detail="parcel_not_found")
    ensure_parcel_media_scope(db, user, parcel)
    return list(
        db.scalars(
            select(ParcelMedia)
            .where(ParcelMedia.parcel_id == parcel.id)
            .order_by(ParcelMedia.captured_at)
        )
    )


def get_parcel_media(
    db: Session, user: User, parcel_id: UUID, media_id: UUID
) -> tuple[Parcel, ParcelMedia, Path]:
    parcel = db.get(Parcel, parcel_id)
    media = db.get(ParcelMedia, media_id)
    if parcel is None or media is None or media.parcel_id != parcel.id:
        raise HTTPException(status_code=404, detail="parcel_media_not_found")
    ensure_parcel_media_scope(db, user, parcel)
    root = Path(get_settings().media_storage_dir).resolve()
    path = (root / media.storage_key).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise HTTPException(status_code=404, detail="parcel_media_not_found")
    return parcel, media, path


def _detect_image_type(content: bytes) -> str | None:
    if content.startswith(b"\xff\xd8\xff") and content.endswith(b"\xff\xd9"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n") and content.endswith(
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    ):
        return "image/png"
    if (
        len(content) >= 12
        and content[:4] == b"RIFF"
        and content[8:12] == b"WEBP"
        and int.from_bytes(content[4:8], "little") == len(content) - 8
    ):
        return "image/webp"
    return None
