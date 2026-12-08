from uuid import uuid4

from app.core.security import hash_password
from app.models import Customer, DeliveryAttempt, Parcel, Permission, Role, Station, User


def test_delivery_run_requires_qr_and_records_success(client, db_session):
    station = Station(code="DRV-DST", name="Driver Destination")
    customer = Customer(name="Recipient")
    sender = Customer(name="Sender")
    permission_keys = [
        "parcel.read",
        "delivery.manage",
        "delivery.operate",
        "return.record",
        "return.dispatch",
    ]
    role = Role(
        key="driver_test_admin",
        name="Driver Test Admin",
        permissions=[Permission(key=key, description=key) for key in permission_keys],
    )
    user = User(
        email="driver-admin@example.test",
        full_name="Driver Admin",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add_all([station, customer, sender, user])
    db_session.flush()
    parcel = Parcel(
        tracking_number="DRV-QR-001",
        sender_id=sender.id,
        recipient_id=customer.id,
        origin_station_id=station.id,
        destination_station_id=station.id,
        status="at_destination_station",
        special_handling_notes="Keep upright",
    )
    db_session.add(parcel)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    run = client.post(
        "/api/v1/runs",
        json={"station_id": str(station.id), "driver_id": str(user.id)},
        headers=headers,
    )
    assert run.status_code == 201
    run_id = run.json()["id"]
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/parcels",
            json={"tracking_number": parcel.tracking_number, "expected_version": 1},
            headers=headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/runs/{run_id}/dispatch",
            json={"client_event_id": str(uuid4()), "expected_version": 2},
            headers=headers,
        ).status_code
        == 200
    )
    assigned_runs = client.get("/api/v1/runs", headers=headers)
    assert assigned_runs.status_code == 200
    assert assigned_runs.json()[0]["id"] == run_id
    run_detail = client.get(f"/api/v1/runs/{run_id}", headers=headers)
    assert run_detail.status_code == 200
    assert run_detail.json()["parcels"][0]["recipient_name"] == customer.name
    assert run_detail.json()["parcels"][0]["special_handling_notes"] == "Keep upright"
    missing_qr = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt",
        json={
            "client_event_id": str(uuid4()),
            "expected_parcel_version": 2,
            "outcome": "delivered",
        },
        headers=headers,
    )
    assert missing_qr.status_code == 422
    event_id = str(uuid4())
    result = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt",
        json={
            "client_event_id": event_id,
            "expected_parcel_version": 2,
            "outcome": "delivered",
            "proof_qr": "recipient-qr-proof-token",
        },
        headers=headers,
    )
    assert result.status_code == 200
    assert result.json()["parcel_status"] == "delivered"
    assert result.json()["attempt_number"] == 1
    attempt = db_session.query(DeliveryAttempt).filter_by(parcel_id=parcel.id).one()
    assert attempt.proof_qr_digest
    assert attempt.proof_qr_digest != "recipient-qr-proof-token"


def test_delivery_failure_two_attempt_limit_and_customer_return_authorization(client, db_session):
    station = Station(code="DRV-RET", name="Return Destination")
    recipient = Customer(name="Recipient")
    sender = Customer(name="Sender")
    permission_keys = [
        "delivery.manage",
        "delivery.operate",
        "return.record",
        "return.dispatch",
    ]
    role = Role(
        key="return_test_admin",
        name="Return Test Admin",
        permissions=[Permission(key=key, description=key) for key in permission_keys],
    )
    user = User(
        email="return-admin@example.test",
        full_name="Return Admin",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add_all([station, recipient, sender, user])
    db_session.flush()
    parcel = Parcel(
        tracking_number="DRV-RET-001",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=station.id,
        destination_station_id=station.id,
        status="at_destination_station",
    )
    db_session.add(parcel)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    parcel_version = 1
    for attempt_number, reason in ((1, "recipient_unavailable"), (2, "other")):
        run = client.post(
            "/api/v1/runs",
            json={"station_id": str(station.id), "driver_id": str(user.id)},
            headers=headers,
        ).json()
        assert (
            client.post(
                f"/api/v1/runs/{run['id']}/parcels",
                json={"tracking_number": parcel.tracking_number, "expected_version": 1},
                headers=headers,
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/runs/{run['id']}/dispatch",
                json={"client_event_id": str(uuid4()), "expected_version": 2},
                headers=headers,
            ).status_code
            == 200
        )
        parcel_version += 1
        failure = client.post(
            f"/api/v1/runs/{run['id']}/parcels/{parcel.id}/attempt",
            json={
                "client_event_id": str(uuid4()),
                "expected_parcel_version": parcel_version,
                "outcome": "failed",
                "failure_reason": reason,
                "notes": f"Recorded driver notes for attempt {attempt_number}",
            },
            headers=headers,
        )
        assert failure.status_code == 200
        assert failure.json()["parcel_status"] == "delivery_failed"
        parcel_version += 1

    third_run = client.post(
        "/api/v1/runs",
        json={"station_id": str(station.id), "driver_id": str(user.id)},
        headers=headers,
    ).json()
    assert (
        client.post(
            f"/api/v1/runs/{third_run['id']}/parcels",
            json={"tracking_number": parcel.tracking_number, "expected_version": 1},
            headers=headers,
        ).status_code
        == 200
    )
    exhausted = client.post(
        f"/api/v1/runs/{third_run['id']}/dispatch",
        json={"client_event_id": str(uuid4()), "expected_version": 2},
        headers=headers,
    )
    assert exhausted.status_code == 409
    assert exhausted.json()["detail"] == "delivery_attempt_limit_reached"

    authorization = client.post(
        f"/api/v1/parcels/{parcel.id}/return-authorizations",
        json={"customer_id": str(sender.id), "client_event_id": str(uuid4())},
        headers=headers,
    )
    assert authorization.status_code == 201
    returned = client.post(
        f"/api/v1/parcels/{parcel.id}/return-dispatch",
        json={"client_event_id": str(uuid4()), "expected_parcel_version": parcel_version},
        headers=headers,
    )
    assert returned.status_code == 200
    assert returned.json()["status"] == "return_in_transit"
