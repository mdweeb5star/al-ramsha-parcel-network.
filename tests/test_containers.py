from uuid import UUID, uuid4

from app.core.security import hash_password
from app.models import Parcel, Permission, Role, Station, User


def test_bag_scans_seals_attaches_and_reconciles_with_manifest(client, db_session):
    permissions = [
        Permission(key="manifest.manage", description="Manage warehouse manifests"),
        Permission(key="manifest.read", description="Read warehouse manifests"),
        Permission(key="warehouse.receive", description="Receive warehouse parcels"),
        Permission(key="customer.create", description="Create customers"),
    ]
    user = User(
        email="container-operator@example.test",
        full_name="Container Operator",
        password_hash=hash_password("correct-password"),
        roles=[
            Role(key="container_operator_test", name="Container Operator", permissions=permissions)
        ],
    )
    source = Station(code="BAG-SRC", name="Bag Source")
    destination = Station(code="BAG-DST", name="Bag Destination")
    db_session.add_all([user, source, destination])
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    sender = client.post("/api/v1/customers", json={"name": "Bag Sender"}, headers=headers).json()
    recipient = client.post(
        "/api/v1/customers", json={"name": "Bag Recipient"}, headers=headers
    ).json()
    parcel = Parcel(
        tracking_number="BAG-PARCEL-1",
        sender_id=UUID(sender["id"]),
        recipient_id=UUID(recipient["id"]),
        origin_station_id=source.id,
        destination_station_id=destination.id,
        status="sorted",
        version=1,
    )
    db_session.add(parcel)
    db_session.commit()

    container = client.post(
        "/api/v1/warehouse/containers",
        json={
            "source_station_id": str(source.id),
            "destination_station_id": str(destination.id),
            "container_type": "bag",
        },
        headers=headers,
    )
    assert container.status_code == 201
    scan_payload = {
        "tracking_number": parcel.tracking_number,
        "client_event_id": str(uuid4()),
    }
    scanned = client.post(
        f"/api/v1/warehouse/containers/{container.json()['id']}/parcels",
        json=scan_payload,
        headers=headers,
    )
    assert scanned.status_code == 200
    assert scanned.json()["parcel_tracking_numbers"] == [parcel.tracking_number]
    assert (
        client.post(
            f"/api/v1/warehouse/containers/{container.json()['id']}/parcels",
            json=scan_payload,
            headers=headers,
        ).status_code
        == 200
    )
    sealed = client.post(
        f"/api/v1/warehouse/containers/{container.json()['id']}/seal", headers=headers
    )
    assert sealed.status_code == 200
    assert sealed.json()["status"] == "sealed"

    manifest = client.post(
        "/api/v1/warehouse/manifests",
        json={"source_station_id": str(source.id), "destination_station_id": str(destination.id)},
        headers=headers,
    ).json()
    attached = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/containers/{container.json()['id']}",
        json={"expected_manifest_version": 1},
        headers=headers,
    )
    assert attached.status_code == 200
    assert attached.json()["version"] == 2
    dispatched = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/dispatch",
        json={"client_event_id": str(uuid4()), "expected_version": 2},
        headers=headers,
    )
    assert dispatched.status_code == 200
    assert (
        client.get(
            f"/api/v1/warehouse/containers/{container.json()['id']}", headers=headers
        ).json()["status"]
        == "dispatched"
    )

    receipt = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
        json={
            "tracking_number": parcel.tracking_number,
            "client_event_id": str(uuid4()),
            "expected_manifest_version": 3,
            "expected_parcel_version": 2,
        },
        headers=headers,
    )
    assert receipt.status_code == 200
    closed = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/close-receipt",
        json={"expected_version": 4},
        headers=headers,
    )
    assert closed.status_code == 200
    received_container = client.get(
        f"/api/v1/warehouse/containers/{container.json()['id']}", headers=headers
    )
    assert received_container.status_code == 200
    assert received_container.json()["status"] == "received"
