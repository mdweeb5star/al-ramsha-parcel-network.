import csv
import io
import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.permissions import require_permission
from app.core.security import hash_password
from app.db.session import get_db
from app.models.identity import (
    AdministrativeAuditEvent,
    PasswordResetToken,
    Permission,
    Role,
    Station,
    User,
)
from app.schemas.admin import (
    AdminAuditRead,
    AdminPermissionRead,
    AdminRolePermissionsUpdate,
    AdminRoleRead,
    AdminUserCreate,
    AdminUserRead,
    AdminUserUpdate,
)

router = APIRouter(prefix="/admin", tags=["administration"])
TENANT_ROLES = {"individual_customer", "merchant_user", "driver"}
PROTECTED_ADMIN_PERMISSIONS = {"user.manage", "role.manage"}


def _permission_keys(user: User) -> set[str]:
    return {permission.key for role in user.roles for permission in role.permissions}


def _read_user(user: User) -> AdminUserRead:
    return AdminUserRead(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        station_id=user.station_id,
        role_keys=sorted(role.key for role in user.roles),
        created_at=user.created_at,
    )


def _record_audit(
    db: Session,
    actor: User,
    action: str,
    target: User | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        AdministrativeAuditEvent(
            actor_id=actor.id,
            target_user_id=target.id if target else None,
            action=action,
            details=details or {},
        )
    )


def _load_roles(db: Session, role_keys: list[str]) -> list[Role]:
    keys = sorted(set(role_keys))
    if len(keys) != len(role_keys):
        raise HTTPException(status_code=422, detail="duplicate_role_key")
    roles = list(db.scalars(select(Role).where(Role.key.in_(keys)).order_by(Role.key)))
    if len(roles) != len(keys):
        raise HTTPException(status_code=422, detail="unknown_role_key")
    if any(role.key in TENANT_ROLES for role in roles):
        raise HTTPException(status_code=422, detail="use_tenant_specific_account_provisioning")
    return roles


def _require_role_management(user: User) -> None:
    if "role.manage" not in _permission_keys(user):
        raise HTTPException(status_code=403, detail="role_permission_denied")


@router.get("/users", response_model=list[AdminUserRead])
def list_users(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("user.read")),
):
    users = db.scalars(
        select(User)
        .options(selectinload(User.roles))
        .order_by(User.created_at.desc(), User.id)
        .offset(offset)
        .limit(limit)
    )
    return [_read_user(user) for user in users]


def _csv_cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.lstrip(" \t\r\n").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _csv_response(filename: str, headers: list[str], rows: list[list[object]]) -> Response:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows([_csv_cell(value) for value in row] for row in rows)
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/users/export.csv", response_class=Response, summary="Export internal users as CSV")
def export_users_csv(
    limit: int = Query(default=2000, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("user.read")),
):
    users = db.scalars(
        select(User)
        .options(selectinload(User.roles))
        .order_by(User.created_at.desc(), User.id)
        .offset(offset)
        .limit(limit)
    )
    rows = [
        [
            user.id,
            user.email,
            user.full_name,
            user.is_active,
            user.station_id,
            ",".join(sorted(role.key for role in user.roles)),
            user.created_at.isoformat() if user.created_at else None,
        ]
        for user in users
    ]
    return _csv_response(
        "al-ramsha-users.csv",
        ["user_id", "email", "full_name", "is_active", "station_id", "roles", "created_at"],
        rows,
    )


@router.post("/users", response_model=AdminUserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_permission("user.manage")),
):
    _require_role_management(actor)
    roles = _load_roles(db, payload.role_keys)
    station = None
    if payload.station_code:
        station = db.scalar(
            select(Station).where(Station.code == payload.station_code.strip(), Station.is_active)
        )
        if station is None:
            raise HTTPException(status_code=422, detail="active_station_not_found")
    user = User(
        email=payload.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        station_id=station.id if station else None,
        is_active=True,
        roles=roles,
    )
    db.add(user)
    try:
        db.flush()
        _record_audit(
            db,
            actor,
            "user.created",
            user,
            {"email": user.email, "role_keys": sorted(role.key for role in roles)},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="user_email_already_exists") from exc
    db.refresh(user)
    return _read_user(user)


@router.patch("/users/{user_id}", response_model=AdminUserRead)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_permission("user.manage")),
):
    user = db.scalar(select(User).options(selectinload(User.roles)).where(User.id == user_id))
    if user is None:
        raise HTTPException(status_code=404, detail="user_not_found")
    if actor.id == user.id and payload.is_active is False:
        raise HTTPException(status_code=409, detail="cannot_deactivate_self")
    if actor.id == user.id and payload.email is not None and payload.email != user.email:
        raise HTTPException(status_code=409, detail="cannot_change_own_email")
    if (payload.email is not None or payload.full_name is not None) and any(
        role.key in TENANT_ROLES for role in user.roles
    ):
        raise HTTPException(
            status_code=422,
            detail="use_tenant_specific_account_provisioning",
        )
    if actor.id == user.id and payload.role_keys is not None:
        current = {role.key for role in user.roles}
        if set(payload.role_keys) != current:
            raise HTTPException(status_code=409, detail="cannot_change_own_roles")
    if payload.role_keys is not None:
        _require_role_management(actor)

    before = {
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "role_keys": sorted(role.key for role in user.roles),
    }
    new_roles = _load_roles(db, payload.role_keys) if payload.role_keys is not None else None
    will_have_admin = (
        any(role.key == "platform_admin" for role in new_roles)
        if new_roles is not None
        else any(role.key == "platform_admin" for role in user.roles)
    )
    will_be_active = payload.is_active if payload.is_active is not None else user.is_active
    active_changed = payload.is_active is not None and user.is_active != payload.is_active
    is_current_active_admin = user.is_active and any(
        role.key == "platform_admin" for role in user.roles
    )
    if is_current_active_admin and (not will_be_active or not will_have_admin):
        is_active_admin = db.scalar(
            select(func.count(User.id))
            .join(User.roles)
            .where(User.is_active.is_(True), Role.key == "platform_admin")
        )
        if is_active_admin <= 1:
            code = (
                "cannot_deactivate_last_platform_admin"
                if not will_be_active
                else "cannot_remove_last_platform_admin"
            )
            raise HTTPException(status_code=409, detail=code)

    email_changed = payload.email is not None and payload.email != user.email
    if payload.email is not None:
        user.email = payload.email
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if email_changed or active_changed:
        user.password_version += 1
    if email_changed:
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=datetime.now(UTC))
        )
    if new_roles is not None:
        user.roles = new_roles
    after = {
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "role_keys": sorted(role.key for role in user.roles),
    }
    if before != after:
        _record_audit(db, actor, "user.updated", user, {"before": before, "after": after})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="user_email_already_exists") from exc
    db.refresh(user)
    return _read_user(user)


@router.get("/roles", response_model=list[AdminRoleRead])
def list_roles(
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("role.read")),
):
    roles = db.scalars(select(Role).options(selectinload(Role.permissions)).order_by(Role.key))
    return [
        AdminRoleRead(
            id=role.id,
            key=role.key,
            name=role.name,
            permission_keys=sorted(permission.key for permission in role.permissions),
        )
        for role in roles
    ]


@router.get("/permissions", response_model=list[AdminPermissionRead])
def list_permissions(
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("role.read")),
):
    return list(db.scalars(select(Permission).order_by(Permission.key)))


@router.put("/roles/{role_key}/permissions", response_model=AdminRoleRead)
def update_role_permissions(
    role_key: str,
    payload: AdminRolePermissionsUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_permission("role.manage")),
):
    role = db.scalar(
        select(Role).options(selectinload(Role.permissions)).where(Role.key == role_key)
    )
    if role is None:
        raise HTTPException(status_code=404, detail="role_not_found")
    permission_keys = sorted(set(payload.permission_keys))
    if len(permission_keys) != len(payload.permission_keys):
        raise HTTPException(status_code=422, detail="duplicate_permission_key")
    permissions = (
        list(db.scalars(select(Permission).where(Permission.key.in_(permission_keys))))
        if permission_keys
        else []
    )
    if len(permissions) != len(permission_keys):
        raise HTTPException(status_code=422, detail="unknown_permission_key")
    previous = sorted(permission.key for permission in role.permissions)
    if role.key == "platform_admin" and not PROTECTED_ADMIN_PERMISSIONS.issubset(
        set(permission_keys)
    ):
        raise HTTPException(
            status_code=409,
            detail="platform_admin_management_permissions_required",
        )
    role.permissions = permissions
    _record_audit(
        db,
        actor,
        "role.permissions_updated",
        details={"role_key": role.key, "before": previous, "after": permission_keys},
    )
    db.commit()
    return AdminRoleRead(
        id=role.id,
        key=role.key,
        name=role.name,
        permission_keys=permission_keys,
    )


@router.get("/audit-events", response_model=list[AdminAuditRead])
def list_admin_audit_events(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("user.read")),
):
    return list(
        db.scalars(
            select(AdministrativeAuditEvent)
            .order_by(AdministrativeAuditEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )


@router.get(
    "/audit-events/export.csv",
    response_class=Response,
    summary="Export administrative audit events as CSV",
)
def export_admin_audit_events_csv(
    limit: int = Query(default=2000, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("user.read")),
):
    events = db.scalars(
        select(AdministrativeAuditEvent)
        .order_by(AdministrativeAuditEvent.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = [
        [
            event.id,
            event.created_at.isoformat() if event.created_at else None,
            event.actor_id,
            event.target_user_id,
            event.action,
            json.dumps(event.details or {}, ensure_ascii=False, sort_keys=True),
        ]
        for event in events
    ]
    return _csv_response(
        "al-ramsha-admin-audit.csv",
        ["event_id", "created_at", "actor_id", "target_user_id", "action", "details_json"],
        rows,
    )
