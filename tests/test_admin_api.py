from app.core.security import hash_password
from app.models import Permission, Role, Station, User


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
