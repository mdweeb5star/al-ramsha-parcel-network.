from datetime import UTC, datetime, timedelta
from hashlib import sha256
import logging
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.core.workspaces import workspaces_for_roles
from app.db.session import get_db
from app.models.identity import PasswordResetToken, User
from app.schemas.auth import (
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequestRead,
    TokenRead,
    UserRead,
)
from app.services.password_reset import send_password_reset_email

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


@router.post("/token", response_model=TokenRead)
def issue_token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenRead(
        access_token=create_access_token(user.id, user.password_version)
    )


@router.post("/password-reset/request", response_model=PasswordResetRequestRead)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.password_reset_email_configured:
        raise HTTPException(status_code=503, detail="password_reset_unavailable")

    email = payload.email.strip().lower()
    user = db.scalar(
        select(User).where(func.lower(User.email) == email).with_for_update()
    )
    if user is None or not user.is_active:
        return PasswordResetRequestRead()

    now = datetime.now(UTC)
    recent_request = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id)
        .order_by(PasswordResetToken.created_at.desc())
        .limit(1)
    )
    if recent_request and (
        now - recent_request.created_at
    ).total_seconds() < settings.password_reset_request_cooldown_seconds:
        return PasswordResetRequestRead()

    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = token_urlsafe(32)
    token_row = PasswordResetToken(
        user_id=user.id,
        token_hash=sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
    )
    db.add(token_row)
    db.commit()

    try:
        send_password_reset_email(settings, user.email, raw_token)
    except Exception as exc:
        logger.warning("Password reset email delivery failed (%s)", type(exc).__name__)
        token_row.used_at = datetime.now(UTC)
        db.commit()

    return PasswordResetRequestRead()


@router.post("/password-reset/confirm")
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    now = datetime.now(UTC)
    token_hash = sha256(payload.token.encode("utf-8")).hexdigest()
    token_row = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == token_hash)
        .with_for_update()
    )
    if (
        token_row is None
        or token_row.used_at is not None
        or token_row.expires_at <= now
    ):
        raise HTTPException(status_code=400, detail="password_reset_token_invalid_or_expired")

    user = db.get(User, token_row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="password_reset_token_invalid_or_expired")

    user.password_hash = hash_password(payload.new_password)
    user.password_version += 1
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.commit()
    return {"message": "password_reset_complete"}


@router.get("/me", response_model=UserRead)
def read_me(user: User = Depends(get_current_user)):
    role_keys = [role.key for role in user.roles]
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "station_id": user.station_id,
        "roles": role_keys,
        "workspaces": workspaces_for_roles(role_keys),
    }
