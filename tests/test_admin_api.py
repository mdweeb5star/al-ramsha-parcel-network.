from datetime import UTC, datetime, timedelta

from app.core.security import hash_password
from app.models import PasswordResetToken, Permission, Role, Station, User


def _user(db, email, role_key, permission_keys):
    permissions = []
    for key in permission_keys:
        permission = db.query(Permission).filter_by(key=key).first()
        if permission is None:
            permission = Permission(key=key, description=key)
        permissions.append(permission)
    role = db.query(Role).filter_by(key=role_key).first() or Role(key=role_key, name=role_key)
    role.permissions = permissions
    user = User(
        email=email,
        full_name="Admin Test",
        password_hash=hash_password("admin-test-password"),
        roles=[role],
    )
    db.add(user)
    db.commit()
    return user


def _headers(client, email):
    response = client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "admin-test-password"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_admin_can_create_list_and_audit_internal_users(client, db_session):
    admin = _user(
        db_session,
        "platform@example.test",
        "platform_admin",
        ["user.read", "user.manage", "role.read", "role.manage"],
    )
    db_session.add(Role(key="warehouse_manager", name="Warehouse Manager"))
    db_session.add(Permission(key="admin.test.permission", description="Test permission"))
    station = Station(code="ADMIN-01", name="Admin Station")
    db_session.add(station)
    db_session.commit()
    headers = _headers(client, admin.email)

    created = client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "  Warehouse.Manager@example.test ",
            "full_name": "Warehouse Manager",
            "password": "temporary-admin-password",
            "role_keys": ["warehouse_manager"],
            "station_code": station.code,
        },
    )
    assert created.status_code == 201, created.text
    user = created.json()
    assert user["email"] == "warehouse.manager@example.test"
    assert user["station_id"] == str(station.id)
    assert user["role_keys"] == ["warehouse_manager"]

    listed = client.get("/api/v1/admin/users", headers=headers)
    assert listed.status_code == 200
    assert any(row["id"] == user["id"] for row in listed.json())
    audit = client.get("/api/v1/admin/audit-events", headers=headers)
    assert audit.status_code == 200
    assert audit.json()[0]["action"] == "user.created"
    assert audit.json()[0]["target_user_id"] == user["id"]

    changed_role = client.put(
        "/api/v1/admin/roles/warehouse_manager/permissions",
        headers=headers,
        json={"permission_keys": ["admin.test.permission"]},
    )
    assert changed_role.status_code == 200
    assert changed_role.json()["permission_keys"] == ["admin.test.permission"]
    assert client.get("/api/v1/admin/permissions", headers=headers).status_code == 200
    audit = client.get("/api/v1/admin/audit-events", headers=headers).json()
    assert any(event["action"] == "role.permissions_updated" for event in audit)


def test_deactivating_user_revokes_existing_access_token(client, db_session):
    admin = _user(
        db_session,
        "deactivation-admin@example.test",
        "platform_admin",
        ["user.manage", "role.manage"],
    )
    target = _user(db_session, "deactivate-me@example.test", "station_staff", [])
    target_headers = _headers(client, target.email)
    response = client.patch(
        f"/api/v1/admin/users/{target.id}",
        headers=_headers(client, admin.email),
        json={"is_active": False},
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401


def test_admin_profile_update_is_audited_revokes_sessions_and_releases_old_email(
    client, db_session
):
    admin = _user(
        db_session,
        "profile-admin@example.test",
        "platform_admin",
        ["user.read", "user.manage", "role.manage"],
    )
    target = _user(db_session, "old-profile@example.test", "station_staff", [])
    target_headers = _headers(client, target.email)
    reset_token = PasswordResetToken(
        user_id=target.id,
        token_hash="a" * 64,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db_session.add(reset_token)
    db_session.commit()

    response = client.patch(
        f"/api/v1/admin/users/{target.id}",
        headers=_headers(client, admin.email),
        json={"email": "  New.Profile@example.test ", "full_name": "  New Display Name  "},
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == "new.profile@example.test"
    assert response.json()["full_name"] == "New Display Name"
    assert client.get("/api/v1/auth/me", headers=target_headers).status_code == 401
    db_session.refresh(reset_token)
    assert reset_token.used_at is not None

    new_login = client.post(
        "/api/v1/auth/token",
        data={"username": "new.profile@example.test", "password": "admin-test-password"},
    )
    assert new_login.status_code == 200
    audit = client.get(
        "/api/v1/admin/audit-events", headers=_headers(client, admin.email)
    ).json()
    profile_event = next(event for event in audit if event["target_user_id"] == str(target.id))
    assert profile_event["action"] == "user.updated"
    assert profile_event["details"]["before"]["email"] == "old-profile@example.test"
    assert profile_event["details"]["after"]["full_name"] == "New Display Name"


def test_admin_profile_update_rejects_duplicate_and_tenant_user(client, db_session):
    admin = _user(
        db_session,
        "profile-guard-admin@example.test",
        "platform_admin",
        ["user.read", "user.manage", "role.manage"],
    )
    target = _user(db_session, "target-profile@example.test", "station_staff", [])
    _user(db_session, "existing-profile@example.test", "station_staff", [])
    merchant = _user(db_session, "merchant-profile@example.test", "merchant_user", [])
    headers = _headers(client, admin.email)

    duplicate = client.patch(
        f"/api/v1/admin/users/{target.id}",
        headers=headers,
        json={"email": "existing-profile@example.test"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "user_email_already_exists"

    tenant_edit = client.patch(
        f"/api/v1/admin/users/{merchant.id}",
        headers=headers,
        json={"full_name": "Changed Outside Merchant Workflow"},
    )
    assert tenant_edit.status_code == 422
    assert tenant_edit.json()["detail"] == "use_tenant_specific_account_provisioning"


def test_admin_permissions_are_separate_and_self_lockout_is_blocked(client, db_session):
    regular = _user(db_session, "readonly@example.test", "readonly", ["user.read"])
    headers = _headers(client, regular.email)
    assert client.get("/api/v1/admin/users", headers=headers).status_code == 200
    assert client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "new@example.test",
            "full_name": "New User",
            "password": "temporary-admin-password",
            "role_keys": ["readonly"],
        },
    ).status_code == 403

    admin = _user(
        db_session,
        "admin@example.test",
        "platform_admin",
        ["user.read", "user.manage", "role.read", "role.manage"],
    )
    admin_headers = _headers(client, admin.email)
    assert client.patch(
        f"/api/v1/admin/users/{admin.id}",
        headers=admin_headers,
        json={"is_active": False},
    ).json()["detail"] == "cannot_deactivate_self"
    role = client.put(
        "/api/v1/admin/roles/platform_admin/permissions",
        headers=admin_headers,
        json={"permission_keys": ["user.read"]},
    )
    assert role.status_code == 409
    assert role.json()["detail"] == "platform_admin_management_permissions_required"


def test_admin_csv_exports_are_utf8_safe_formula_neutral_and_permission_gated(client, db_session):
    admin = _user(
        db_session,
        "csv-admin@example.test",
        "platform_admin",
        ["user.read", "role.read", "role.manage"],
    )
    formula_user = _user(db_session, "csv-user@example.test", "station_staff", [])
    formula_user.full_name = "=HYPERLINK(\"https://bad.example\")"
    db_session.commit()
    headers = _headers(client, admin.email)

    users = client.get("/api/v1/admin/users/export.csv", headers=headers)
    assert users.status_code == 200
    assert users.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=\"al-ramsha-users.csv\"" in users.headers["content-disposition"]
    assert users.headers["cache-control"] == "no-store"
    assert users.content.startswith(b"\xef\xbb\xbf")
    assert "'=HYPERLINK(" in users.text
    assert "password_hash" not in users.text

    audit = client.get("/api/v1/admin/audit-events/export.csv?limit=1", headers=headers)
    assert audit.status_code == 200
    assert "al-ramsha-admin-audit.csv" in audit.headers["content-disposition"]
    assert "event_id,created_at,actor_id,target_user_id,action,details_json" in audit.text

    no_permission = _user(db_session, "csv-denied@example.test", "station_staff", [])
    assert client.get(
        "/api/v1/admin/users/export.csv", headers=_headers(client, no_permission.email)
    ).status_code == 403
    assert client.get(
        "/api/v1/admin/audit-events/export.csv?limit=2001", headers=headers
    ).status_code == 422


def test_admin_cannot_use_internal_user_route_for_tenant_accounts(client, db_session):
    admin = _user(
        db_session,
        "tenant-admin@example.test",
        "platform_admin",
        ["user.manage", "role.manage"],
    )
    db_session.add(Role(key="merchant_user", name="Merchant User"))
    db_session.commit()
    response = client.post(
        "/api/v1/admin/users",
        headers=_headers(client, admin.email),
        json={
            "email": "merchant@example.test",
            "full_name": "Merchant",
            "password": "temporary-admin-password",
            "role_keys": ["merchant_user"],
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "use_tenant_specific_account_provisioning"
