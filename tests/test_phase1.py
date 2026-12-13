from fastapi import Depends

from app.core.permissions import require_permission
from app.core.security import hash_password, verify_password
from app.main import app
from app.models import Permission, Role, Station, User


@app.get("/api/v1/test/permission-probe", include_in_schema=False)
def permission_probe(user: User = Depends(require_permission("parcel.read"))):
    return {"user_id": str(user.id)}


def test_live_and_ready_health(client):
    assert client.get("/api/v1/health/live").json() == {"status": "live"}
    assert client.get("/api/v1/health/ready").status_code == 200


def test_password_hash_is_verified_without_storing_plaintext():
    raw_password = "a-long-test-password"
    hashed = hash_password(raw_password)
    assert hashed != raw_password
    assert verify_password(raw_password, hashed)
    assert not verify_password("wrong-password", hashed)


def test_login_and_authenticated_identity(client, db_session):
    user = User(
        email="operator@example.test",
        full_name="Test Operator",
        password_hash=hash_password("correct-password"),
    )
    db_session.add(user)
    db_session.commit()

    response = client.post(
        "/api/v1/auth/token",
        data={"username": "operator@example.test", "password": "correct-password"},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    identity = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert identity.status_code == 200
    assert identity.json()["email"] == "operator@example.test"


def test_invalid_credentials_and_inactive_user_are_rejected(client, db_session):
    user = User(
        email="inactive@example.test",
        full_name="Inactive",
        password_hash=hash_password("correct-password"),
        is_active=False,
    )
    db_session.add(user)
    db_session.commit()
    response = client.post(
        "/api/v1/auth/token",
        data={"username": "inactive@example.test", "password": "correct-password"},
    )
    assert response.status_code == 401
    assert (
        client.post(
            "/api/v1/auth/token",
            data={"username": "inactive@example.test", "password": "wrong-password"},
        ).status_code
        == 401
    )


def test_password_change_requires_current_password_and_revokes_existing_tokens(client, db_session):
    user = User(
        email="change-password@example.test",
        full_name="Password Change",
        password_hash=hash_password("old-password-long"),
    )
    db_session.add(user)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "old-password-long"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    bad_current = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "wrong-password", "new_password": "new-password-long"},
        headers=headers,
    )
    assert bad_current.status_code == 400
    assert bad_current.json()["detail"] == "current_password_incorrect"

    changed = client.post(
        "/api/v1/auth/password/change",
        json={"current_password": "old-password-long", "new_password": "new-password-long"},
        headers=headers,
    )
    assert changed.status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "old-password-long"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "new-password-long"},
    ).status_code == 200


def test_existing_token_is_rejected_after_user_is_deactivated(client, db_session):
    user = User(
        email="staff@example.test",
        full_name="Staff",
        password_hash=hash_password("correct-password"),
    )
    db_session.add(user)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    user.is_active = False
    db_session.commit()
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_permission_guard_allows_grant_and_denies_missing_grant(client, db_session):
    permission = Permission(key="parcel.read", description="Read parcels")
    role = Role(key="test_reader", name="Test Reader", permissions=[permission])
    user = User(
        email="reader@example.test",
        full_name="Reader",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add(user)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    response = client.get(
        "/api/v1/test/permission-probe",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200

    role.permissions.clear()
    db_session.commit()
    denied = client.get(
        "/api/v1/test/permission-probe",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert denied.status_code == 403


def test_openapi_documents_bearer_auth(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/auth/token" in schema["paths"]
    assert "/api/v1/health/live" in schema["paths"]
    assert "/api/v1/parcels/{parcel_id}/events" in schema["paths"]
    assert schema["paths"]["/api/v1/auth/me"]["get"]["security"]
    assert "OAuth2PasswordBearer" in schema["components"]["securitySchemes"]


def test_customer_and_parcel_lifecycle_is_audited(client, db_session):
    origin = Station(code="ORG", name="Origin")
    destination = Station(code="DST", name="Destination")
    permissions = [
        Permission(key="customer.create", description="Create customers"),
        Permission(key="parcel.create", description="Create parcels"),
        Permission(key="parcel.read", description="Read parcels"),
        Permission(key="parcel.transition", description="Transition parcels"),
    ]
    role = Role(key="parcel_operator", name="Parcel Operator", permissions=permissions)
    user = User(
        email="parcel-operator@example.test",
        full_name="Parcel Operator",
        password_hash=hash_password("correct-password"),
        station=origin,
        roles=[role],
    )
    db_session.add_all([origin, destination, user])
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    sender = client.post("/api/v1/customers", json={"name": "Sender"}, headers=headers).json()
    recipient = client.post("/api/v1/customers", json={"name": "Recipient"}, headers=headers).json()
    created = client.post(
        "/api/v1/parcels",
        json={
            "tracking_number": "AR-0001",
            "sender_id": sender["id"],
            "recipient_id": recipient["id"],
            "origin_station_id": str(origin.id),
            "destination_station_id": str(destination.id),
        },
        headers=headers,
    )
    assert created.status_code == 201
    parcel = created.json()
    transitioned = client.post(
        f"/api/v1/parcels/{parcel['id']}/transitions",
        json={
            "client_event_id": "762c2158-5e31-4d83-a90b-16406050d644",
            "to_status": "collected",
            "expected_version": 1,
            "station_id": str(origin.id),
        },
        headers=headers,
    )
    assert transitioned.status_code == 200
    assert transitioned.json()["status"] == "collected"
    assert transitioned.json()["version"] == 2
    history = client.get(f"/api/v1/parcels/{parcel['id']}/events", headers=headers)
    assert history.status_code == 200
    assert [event["to_status"] for event in history.json()] == ["registered", "collected"]
    assert history.json()[0]["from_status"] is None
    assert history.json()[1]["from_status"] == "registered"
    assert all(event["actor_id"] == str(user.id) for event in history.json())


def test_parcel_rejects_invalid_transition_and_out_of_scope_access(client, db_session):
    origin = Station(code="O2", name="Origin 2")
    destination = Station(code="D2", name="Destination 2")
    other_station = Station(code="OTHER", name="Other")
    permission = Permission(key="parcel.transition", description="Transition parcels")
    role = Role(key="scoped_operator", name="Scoped Operator", permissions=[permission])
    user = User(
        email="scoped@example.test",
        full_name="Scoped Operator",
        password_hash=hash_password("correct-password"),
        station=origin,
        roles=[role],
    )
    db_session.add_all([origin, destination, other_station, user])
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    from app.models import Customer, Parcel

    sender = Customer(name="A")
    recipient = Customer(name="B")
    db_session.add_all([sender, recipient])
    db_session.flush()
    parcel = Parcel(
        tracking_number="AR-0002",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=origin.id,
        destination_station_id=destination.id,
    )
    db_session.add(parcel)
    db_session.commit()
    invalid = client.post(
        f"/api/v1/parcels/{parcel.id}/transitions",
        json={
            "client_event_id": "dff2b147-5540-45e7-bc89-036cc75865bc",
            "to_status": "delivered",
            "expected_version": 1,
            "station_id": str(origin.id),
        },
        headers=headers,
    )
    assert invalid.status_code == 409
    out_of_scope = client.post(
        f"/api/v1/parcels/{parcel.id}/transitions",
        json={
            "client_event_id": "dff2b147-5540-45e7-bc89-036cc75865bd",
            "to_status": "collected",
            "expected_version": 1,
            "station_id": str(other_station.id),
        },
        headers=headers,
    )
    assert out_of_scope.status_code == 404
    history_denied = client.get(f"/api/v1/parcels/{parcel.id}/events", headers=headers)
    assert history_denied.status_code == 403


def test_public_tracking_is_available_without_login_and_excludes_private_fields(client, db_session):
    from uuid import uuid4

    from app.models import Customer, Parcel, ParcelEvent

    actor = User(
        email="tracking-operator@example.test",
        full_name="Tracking Operator",
        password_hash=hash_password("correct-password"),
    )
    sender = Customer(name="Private Sender", phone="0910000000", address_text="Private address")
    recipient = Customer(name="Private Recipient", email="private@example.test")
    origin = Station(code="TRACK-O", name="Tracking Origin")
    destination = Station(code="TRACK-D", name="Tracking Destination")
    db_session.add_all([actor, sender, recipient, origin, destination])
    db_session.flush()
    parcel = Parcel(
        tracking_number="PUBLIC-TRACK-TEST",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=origin.id,
        destination_station_id=destination.id,
        status="in_transit",
    )
    db_session.add(parcel)
    db_session.flush()
    db_session.add(
        ParcelEvent(
            client_event_id=uuid4(),
            parcel_id=parcel.id,
            actor_id=actor.id,
            from_status="sorted",
            to_status="in_transit",
            reason="Confidential operational note",
        )
    )
    db_session.commit()

    response = client.get("/api/v1/public/tracking/PUBLIC-TRACK-TEST")
    assert response.status_code == 200
    assert response.json()["current_status"] == "in_transit"
    assert response.json()["events"][0]["status"] == "in_transit"
    serialized = response.text
    assert "Private Sender" not in serialized
    assert "Private Recipient" not in serialized
    assert "0910000000" not in serialized
    assert "private@example.test" not in serialized
    assert "Private address" not in serialized
    assert "Confidential operational note" not in serialized

    missing = client.get("/api/v1/public/tracking/UNKNOWN-PUBLIC-TRACK-TEST")
    assert missing.status_code == 404
