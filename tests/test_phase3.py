from uuid import UUID, uuid4

from app.core.security import hash_password
from app.models import ParcelEvent, Permission, Role, Station, User


def test_collection_sort_dispatch_receiving_and_manifest_variance(client, db_session):
    origin = Station(code="WH-ORG", name="Warehouse Origin")
    destination = Station(code="WH-DST", name="Warehouse Destination")
    permission_keys = [
        "customer.create",
        "parcel.create",
        "parcel.read",
        "parcel.transition",
        "collection.manage",
        "warehouse.receive",
        "warehouse.sort",
        "manifest.manage",
        "manifest.read",
        "support.ticket.manage",
    ]
    permissions = [Permission(key=key, description=key) for key in permission_keys]
    role = Role(key="warehouse_test_admin", name="Warehouse Test Admin", permissions=permissions)
    user = User(
        email="warehouse-admin@example.test",
        full_name="Warehouse Admin",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add_all([origin, destination, user])
    db_session.commit()
    headers = {
        "Authorization": "Bearer "
        + client.post(
            "/api/v1/auth/token",
            data={"username": user.email, "password": "correct-password"},
        ).json()["access_token"]
    }

    parcels = []
    for suffix in ("one", "two", "extra"):
        sender = client.post(
            "/api/v1/customers", json={"name": f"Sender {suffix}"}, headers=headers
        ).json()
        recipient = client.post(
            "/api/v1/customers", json={"name": f"Recipient {suffix}"}, headers=headers
        ).json()
        response = client.post(
            "/api/v1/parcels",
            json={
                "tracking_number": f"WH-{suffix.upper()}",
                "sender_id": sender["id"],
                "recipient_id": recipient["id"],
                "origin_station_id": str(origin.id),
                "destination_station_id": str(destination.id),
            },
            headers=headers,
        )
        assert response.status_code == 201
        parcels.append(response.json())

    batch = client.post(
        "/api/v1/warehouse/collection-batches",
        json={"station_id": str(origin.id)},
        headers=headers,
    ).json()
    for parcel in parcels[:2]:
        scan = client.post(
            f"/api/v1/warehouse/collection-batches/{batch['id']}/scans",
            json={
                "tracking_number": parcel["tracking_number"],
                "client_event_id": str(uuid4()),
                "expected_version": 1,
            },
            headers=headers,
        )
        assert scan.status_code == 200
        assert scan.json()["status"] == "collected"
    assert (
        client.post(
            f"/api/v1/warehouse/collection-batches/{batch['id']}/close", headers=headers
        ).json()["status"]
        == "closed"
    )

    for parcel in parcels[:2]:
        tracking = parcel["tracking_number"]
        received = client.post(
            "/api/v1/warehouse/local-receipts",
            json={
                "tracking_number": tracking,
                "client_event_id": str(uuid4()),
                "expected_version": 2,
            },
            headers=headers,
        )
        assert received.status_code == 200
        sorted_parcel = client.post(
            "/api/v1/warehouse/sort-scans",
            json={
                "tracking_number": tracking,
                "client_event_id": str(uuid4()),
                "expected_version": 3,
                "lane": "to-destination",
            },
            headers=headers,
        )
        assert sorted_parcel.status_code == 200
        assert sorted_parcel.json()["status"] == "sorted"

    manifest = client.post(
        "/api/v1/warehouse/manifests",
        json={
            "source_station_id": str(origin.id),
            "destination_station_id": str(destination.id),
        },
        headers=headers,
    ).json()
    for expected_version, parcel in enumerate(parcels[:2], start=1):
        added = client.post(
            f"/api/v1/warehouse/manifests/{manifest['id']}/parcels",
            json={
                "tracking_number": parcel["tracking_number"],
                "expected_version": expected_version,
            },
            headers=headers,
        )
        assert added.status_code == 200
    dispatched = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/dispatch",
        json={"client_event_id": str(uuid4()), "expected_version": 3},
        headers=headers,
    )
    assert dispatched.status_code == 200
    assert dispatched.json()["status"] == "dispatched"
    assert (
        db_session.query(ParcelEvent)
        .filter_by(manifest_id=UUID(manifest["id"]), to_status="in_transit")
        .count()
        == 2
    )

    expected_receipt_event = str(uuid4())
    receipt_body = {
        "tracking_number": parcels[0]["tracking_number"],
        "client_event_id": expected_receipt_event,
        "expected_manifest_version": 4,
        "expected_parcel_version": 5,
    }
    receipt = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
        json=receipt_body,
        headers=headers,
    )
    assert receipt.status_code == 200
    assert receipt.json()["status"] == "at_destination_station"
    receipt_event = db_session.query(ParcelEvent).filter_by(
        client_event_id=UUID(expected_receipt_event)
    ).one()
    assert receipt_event.manifest_id == UUID(manifest["id"])
    assert (
        client.post(
            f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
            json=receipt_body,
            headers=headers,
        ).status_code
        == 200
    )

    extra = parcels[2]
    for expected_version, status_name in enumerate(
        ("collected", "at_origin_station", "sorted", "in_transit"), start=1
    ):
        response = client.post(
            f"/api/v1/parcels/{extra['id']}/transitions",
            json={
                "client_event_id": str(uuid4()),
                "to_status": status_name,
                "expected_version": expected_version,
                "station_id": str(origin.id),
            },
            headers=headers,
        )
        assert response.status_code == 200
    extra_receipt = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/receipts",
        json={
            "tracking_number": extra["tracking_number"],
            "client_event_id": str(uuid4()),
            "expected_manifest_version": 5,
            "expected_parcel_version": 5,
            "condition": "damaged",
        },
        headers=headers,
    )
    assert extra_receipt.status_code == 200

    closed = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/close-receipt",
        json={"expected_version": 6},
        headers=headers,
    )
    assert closed.status_code == 200
    summary = client.get(f"/api/v1/warehouse/manifests/{manifest['id']}", headers=headers)
    assert summary.status_code == 200
    result = summary.json()
    assert result["status"] == "received"
    assert result["missing_tracking_numbers"] == [parcels[1]["tracking_number"]]
    assert result["extra_tracking_numbers"] == [extra["tracking_number"]]
    assert result["damaged_tracking_numbers"] == [extra["tracking_number"]]
    escalation = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/escalate-variances",
        headers=headers,
    )
    assert escalation.status_code == 201
    escalation_body = escalation.json()
    assert escalation_body["priority"] == "urgent"
    assert escalation_body["status"] == "open"
    repeat = client.post(
        f"/api/v1/warehouse/manifests/{manifest['id']}/escalate-variances",
        headers=headers,
    )
    assert repeat.status_code == 201
    assert repeat.json()["ticket_id"] == escalation_body["ticket_id"]
    ticket_list = client.get("/api/v1/support/tickets", headers=headers)
    assert ticket_list.status_code == 200
    assert any(t["id"] == escalation_body["ticket_id"] for t in ticket_list.json())
    assert "no financial adjustment" in ticket_list.json()[0]["messages"][0]["body"]
