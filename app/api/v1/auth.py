import logging
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.core.workspaces import workspaces_for_roles
from app.db.session import get_db
from app.models.identity import CustomerAccountVerificationToken, PasswordResetToken, Role, User
from app.models.network import DriverProfile, merchant_users
from app.models.parcel import Customer
from app.schemas.auth import (
    CustomerAccountMessage,
    CustomerAccountRegister,
    CustomerAccountVerify,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetRequestRead,
    TokenRead,
    UserRead,
)
from app.services.password_reset import (
    send_customer_verification_email,
    send_password_reset_email,
    send_password_reset_sms,
)

router = APIRouter(prefix="/auth", tags=["authentication"])
logger = logging.getLogger(__name__)
CUSTOMER_REGISTRATION_MESSAGE = (
    "If an eligible customer record exists, a verification email will be sent."
)


def _as_utc(value: datetime) -> datetime:
    """SQLite drops timezone metadata; interpret stored UTC timestamps consistently."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


@router.post(
    "/customer/register",
    response_model=CustomerAccountMessage,
    summary="Request a verified customer account for an existing customer record",
)
def register_customer_account(payload: CustomerAccountRegister, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.password_reset_email_configured:
        raise HTTPException(status_code=503, detail="customer_registration_unavailable")
    email = payload.email.strip().lower()
    customers = list(
        db.scalars(
            select(Customer)
            .where(func.lower(Customer.email) == email)
            .limit(2)
        )
    )
    if len(customers) != 1:
        return CustomerAccountMessage(message=CUSTOMER_REGISTRATION_MESSAGE)
    customer = customers[0]
    if (
        customer.email is None
        or db.scalar(select(User.id).where(User.customer_id == customer.id))
        or db.scalar(select(User.id).where(func.lower(User.email) == email))
    ):
        return CustomerAccountMessage(message=CUSTOMER_REGISTRATION_MESSAGE)

    now = datetime.now(UTC)
    latest = db.scalar(
        select(CustomerAccountVerificationToken)
        .where(CustomerAccountVerificationToken.customer_id == customer.id)
        .order_by(CustomerAccountVerificationToken.created_at.desc())
        .limit(1)
    )
    cooldown_elapsed = (
        (now - _as_utc(latest.created_at)).total_seconds() if latest else None
    )
    if (
        cooldown_elapsed is not None
        and cooldown_elapsed < settings.password_reset_request_cooldown_seconds
    ):
        return CustomerAccountMessage(message=CUSTOMER_REGISTRATION_MESSAGE)

    db.execute(
        update(CustomerAccountVerificationToken)
        .where(
            CustomerAccountVerificationToken.customer_id == customer.id,
            CustomerAccountVerificationToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = token_urlsafe(32)
    token_row = CustomerAccountVerificationToken(
        customer_id=customer.id,
        email=customer.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        token_hash=sha256(raw_token.encode("utf-8")).hexdigest(),
        expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
    )
    db.add(token_row)
    db.commit()

    try:
        send_customer_verification_email(settings, customer.email, raw_token)
    except Exception as exc:
        logger.warning("Customer account verification delivery failed (%s)", type(exc).__name__)
        token_row.used_at = datetime.now(UTC)
        db.commit()
    return CustomerAccountMessage(message=CUSTOMER_REGISTRATION_MESSAGE)


@router.post(
    "/customer/verify",
    summary="Verify email and activate a customer account",
)
def verify_customer_account(payload: CustomerAccountVerify, db: Session = Depends(get_db)):
    now = datetime.now(UTC)
    token_hash = sha256(payload.token.encode("utf-8")).hexdigest()
    token_row = db.scalar(
        select(CustomerAccountVerificationToken)
        .where(CustomerAccountVerificationToken.token_hash == token_hash)
        .with_for_update()
    )
    if (
        token_row is None
        or token_row.used_at is not None
        or _as_utc(token_row.expires_at) <= now
    ):
        raise HTTPException(status_code=400, detail="customer_verification_invalid_or_expired")

    customer = db.scalar(
        select(Customer).where(Customer.id == token_row.customer_id).with_for_update()
    )
    if (
        customer is None
        or customer.email is None
        or customer.email.strip().lower() != token_row.email.strip().lower()
        or db.scalar(select(User.id).where(User.customer_id == customer.id)) is not None
        or db.scalar(select(User.id).where(func.lower(User.email) == token_row.email.lower()))
        is not None
    ):
        raise HTTPException(status_code=400, detail="customer_verification_invalid_or_expired")

    role = db.scalar(select(Role).where(Role.key == "individual_customer"))
    if role is None:
        raise HTTPException(status_code=503, detail="customer_account_role_unavailable")
    user = User(
        email=token_row.email,
        full_name=token_row.full_name,
        password_hash=token_row.password_hash,
        customer_id=customer.id,
        roles=[role],
    )
    db.add(user)
    token_row.used_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="customer_verification_invalid_or_expired",
        ) from None
    return {"message": "customer_account_verified"}


def _normalize_phone_number(value: str) -> str | None:
    """Normalize a phone number to E.164; unprefixed local numbers use Libya's +218 code."""
    raw = value.strip()
    digits = re.sub(r"\D", "", raw)
    has_international_prefix = raw.startswith("+") or digits.startswith("00")
    if digits.startswith("00"):
        digits = digits[2:]
    elif digits.startswith("0"):
        digits = "218" + digits[1:]
    elif not has_international_prefix and not digits.startswith("218") and len(digits) <= 10:
        digits = "218" + digits
    if not 8 <= len(digits) <= 15:
        return None
    return "+" + digits


def _find_driver_by_phone(db: Session, phone_number: str) -> User | None:
    normalized = _normalize_phone_number(phone_number)
    if normalized is None:
        return None
    digits = normalized[1:]
    local = "0" + digits[3:] if digits.startswith("218") else digits
    candidates = {digits, local, "00" + digits}
    stored_digits = func.trim(DriverProfile.phone_number)
    for character in ("+", " ", "-", "(", ")", "."):
        stored_digits = func.replace(stored_digits, character, "")
    matches = list(
        db.scalars(
            select(User)
            .join(DriverProfile, DriverProfile.user_id == User.id)
            .where(
                stored_digits.in_(candidates),
                DriverProfile.status == "active",
            )
            .limit(2)
        )
    )
    return matches[0] if len(matches) == 1 else None


@router.post(
    "/token",
    response_model=TokenRead,
    summary="Sign in with email or an active driver's phone number",
)
def issue_token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    if "@" in form.username:
        user = db.scalar(
            select(User).where(func.lower(User.email) == form.username.strip().lower())
        )
    else:
        user = _find_driver_by_phone(db, form.username)
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenRead(
        access_token=create_access_token(user.id, user.password_version)
    )


@router.post(
    "/password-reset/request",
    response_model=PasswordResetRequestRead,
    summary="Request a reset link by email or SMS",
)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    identifier = payload.contact_identifier
    is_email = "@" in identifier
    normalized_phone = None if is_email else _normalize_phone_number(identifier)
    if not is_email and normalized_phone is None:
        raise HTTPException(status_code=422, detail="valid_phone_required")
    if is_email and not settings.password_reset_email_configured:
        raise HTTPException(status_code=503, detail="password_reset_unavailable")
    if not is_email and not settings.password_reset_sms_configured:
        raise HTTPException(status_code=503, detail="password_reset_sms_unavailable")

    if is_email:
        user = db.scalar(
            select(User)
            .where(func.lower(User.email) == identifier.lower())
            .with_for_update()
        )
    else:
        user = _find_driver_by_phone(db, normalized_phone or "")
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
        if is_email:
            send_password_reset_email(settings, user.email, raw_token)
        else:
            assert normalized_phone is not None
            send_password_reset_sms(settings, normalized_phone, raw_token)
    except Exception as exc:
        channel = "email" if is_email else "sms"
        logger.warning("Password reset %s delivery failed (%s)", channel, type(exc).__name__)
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
def read_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role_keys = [role.key for role in user.roles]
    merchant_ids = list(
        db.scalars(
            select(merchant_users.c.merchant_id)
            .where(merchant_users.c.user_id == user.id)
            .order_by(merchant_users.c.merchant_id)
        )
    )
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "station_id": user.station_id,
        "merchant_ids": merchant_ids,
        "roles": role_keys,
        "workspaces": workspaces_for_roles(role_keys),
    }


@router.post("/password/change", summary="Change the signed-in user's password")
def change_password(
    payload: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="current_password_incorrect")
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="new_password_must_be_different")
    user.password_hash = hash_password(payload.new_password)
    user.password_version += 1
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(UTC))
    )
    db.commit()
    return {"message": "password_changed_sign_in_again"}
