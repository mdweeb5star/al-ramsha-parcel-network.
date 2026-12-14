from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from app.core.security import hash_password
from app.models import (
    MerchantSubscription,
    ParcelEvent,
    Permission,
    Role,
    ServiceCity,
    ServiceZone,
    Station,
    SubscriptionPlan,
    User,
)


def _token(client, email):
    return client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "correct-password"},
    ).json()["access_token"]


def test_openapi_groups_network_merchants_and_fleet_endpoints(client):
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "network" in paths["/api/v1/service-cities"]["get"]["tags"]
    assert "merchants" in paths["/api/v1/merchants"]["get"]["tags"]
    assert "fleet" in paths["/api/v1/drivers"]["get"]["tags"]


def test_scheduled_collection_and_distribution_sessions(client, db_session):
    from datetime import time
    from uuid import UUID, uuid4

    from app.models import (
        CollectionBatch,
        CollectionBatchItem,
        MobileStationProfile,
        Parcel,
        Permission,
        Role,
        ServiceCity,
        ServiceZone,
        Station,
        StationSchedule,
        StationSessionScan,
        User,
    )

    origin = Station(code="SESSION-ORG", name="Session Origin")
    destination = Station(code="SESSION-DST", name="Session Destination")
    city = ServiceCity(code="SESSION-CITY", name_en="Session City")
    db_session.add_all([origin, destination, city])
    db_session.flush()
    zone = ServiceZone(city_id=city.id, code="SESSION-ZONE", name_en="Session Zone")
    db_session.add(zone)
    db_session.flush()
    db_session.add_all(
        [
            MobileStationProfile(station_id=origin.id, zone_id=zone.id),
            MobileStationProfile(station_id=destination.id, zone_id=zone.id),
        ]
    )
    collection_schedule = StationSchedule(
        station_id=origin.id,
        service_type="collection",
        weekday=0,
        starts_at=time(9),
        ends_at=time(12),
    )
    distribution_schedule = StationSchedule(
        station_id=destination.id,
        service_type="distribution",
        weekday=0,
        starts_at=time(13),
        ends_at=time(16),
    )
    role = Role(
        key="session_operator_test",
        name="Session Operator",
        permissions=[
            Permission(key="collection.manage", description="Collect parcels"),
            Permission(key="delivery.operate", description="Run distribution"),
            Permission(key="customer.create", description="Create customers"),
            Permission(key="parcel.create", description="Create parcels"),
            Permission(key="parcel.read", description="Read parcels"),
        ],
    )
    user = User(
        email="session-operator@example.test",
        full_name="Session Operator",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add_all([collection_schedule, distribution_schedule, user])
    db_session.commit()
    headers = {"Authorization": f"Bearer {_token(client, user.email)}"}
    service_day = date(2026, 12, 7)  # Monday; matches both schedules.

    wrong_day = client.post(
        "/api/v1/station-sessions",
        json={"schedule_id": str(collection_schedule.id), "service_date": "2026-12-08"},
        headers=headers,
    )
    assert wrong_day.status_code == 422
    collection_session = client.post(
        "/api/v1/station-sessions",
        json={"schedule_id": str(collection_schedule.id), "service_date": service_day.isoformat()},
        headers=headers,
    )
    assert collection_session.status_code == 201
    batch = db_session.get(CollectionBatch, UUID(collection_session.json()["collection_batch_id"]))
    assert batch is not None and batch.status == "open"
    sender = client.post(
        "/api/v1/customers", json={"name": "Session Sender"}, headers=headers
    ).json()
    recipient = client.post(
        "/api/v1/customers", json={"name": "Session Recipient"}, headers=headers
    ).json()
    booked = client.post(
        "/api/v1/parcels",
        json={
            "tracking_number": "SESSION-COLLECT-1",
            "sender_id": sender["id"],
            "recipient_id": recipient["id"],
            "origin_station_id": str(origin.id),
            "destination_station_id": str(destination.id),
            "special_handling_notes": "Keep upright",
        },
        headers=headers,
    ).json()
    eligible_url = (
        f"/api/v1/station-sessions/{collection_session.json()['id']}/eligible-parcels"
    )
    eligible = client.get(eligible_url, headers=headers)
    assert eligible.status_code == 200
    assert eligible.json()["total"] == 1
    assert eligible.json()["items"] == [{"tracking_number": "SESSION-COLLECT-1", "version": 1}]
    assert "Session Sender" not in eligible.text
    collect_payload = {
        "tracking_number": booked["tracking_number"],
        "client_event_id": str(uuid4()),
        "expected_version": 1,
    }
    collected = client.post(
        f"/api/v1/station-sessions/{collection_session.json()['id']}/scans",
        json=collect_payload,
        headers=headers,
    )
    assert collected.status_code == 200
    assert collected.json()["parcel_status"] == "collected"
    assert client.get(eligible_url, headers=headers).json()["items"] == []
    collect_event = db_session.query(ParcelEvent).filter_by(
        client_event_id=UUID(collect_payload["client_event_id"])
    ).one()
    assert collect_event.collection_batch_id == batch.id
    assert collect_event.station_session_id == UUID(collection_session.json()["id"])
    assert db_session.query(CollectionBatchItem).filter_by(batch_id=batch.id).count() == 1
    parcel_read = client.get(f"/api/v1/parcels/{booked['id']}", headers=headers)
    assert parcel_read.json()["canonical_status"] == "COLLECTED"
    assert parcel_read.json()["special_handling_notes"] == "Keep upright"
    assert (
        client.post(
            f"/api/v1/station-sessions/{collection_session.json()['id']}/scans",
            json=collect_payload,
            headers=headers,
        ).json()
        == collected.json()
    )
    second_parcel = Parcel(
        tracking_number="SESSION-COLLECT-2",
        sender_id=UUID(sender["id"]),
        recipient_id=UUID(recipient["id"]),
        origin_station_id=origin.id,
        destination_station_id=destination.id,
    )
    db_session.add(second_parcel)
    db_session.commit()
    assert client.get(eligible_url, headers=headers).json()["items"] == [
        {"tracking_number": "SESSION-COLLECT-2", "version": 1}
    ]
    batch_scan = client.post(
        f"/api/v1/warehouse/collection-batches/{batch.id}/scans",
        json={
            "tracking_number": second_parcel.tracking_number,
            "client_event_id": str(uuid4()),
            "expected_version": 1,
        },
        headers=headers,
    )
    assert batch_scan.status_code == 200
    assert (
        db_session.query(StationSessionScan)
        .filter_by(session_id=UUID(collection_session.json()["id"]))
        .count()
        == 2
    )
    assert (
        client.post(
            f"/api/v1/station-sessions/{collection_session.json()['id']}/close", headers=headers
        ).json()["status"]
        == "closed"
    )
    assert db_session.get(CollectionBatch, batch.id).status == "closed"
    assert client.get(eligible_url, headers=headers).status_code == 409

    ready_parcel = Parcel(
        tracking_number="SESSION-READY-1",
        sender_id=UUID(sender["id"]),
        recipient_id=UUID(recipient["id"]),
        origin_station_id=origin.id,
        destination_station_id=destination.id,
        status="at_destination_station",
        version=1,
    )
    db_session.add(ready_parcel)
    db_session.commit()
    distribution_session = client.post(
        "/api/v1/station-sessions",
        json={
            "schedule_id": str(distribution_schedule.id),
            "service_date": service_day.isoformat(),
        },
        headers=headers,
    )
    assert distribution_session.status_code == 201
    ready = client.post(
        f"/api/v1/station-sessions/{distribution_session.json()['id']}/scans",
        json={
            "tracking_number": ready_parcel.tracking_number,
            "client_event_id": str(uuid4()),
            "expected_version": 1,
        },
        headers=headers,
    )
    assert ready.status_code == 200
    assert ready.json()["parcel_status"] == "ready_for_collection"
    pickup_qr = client.post(f"/api/v1/parcels/{ready_parcel.id}/pickup-qr", headers=headers)
    assert pickup_qr.status_code == 200
    pickup_event_id = str(uuid4())
    pickup_url = f"/api/v1/station-sessions/{distribution_session.json()['id']}/pickup-scans"
    pickup_payload = {
        "tracking_number": ready_parcel.tracking_number,
        "qr_payload": pickup_qr.json()["qr_payload"],
        "client_event_id": pickup_event_id,
        "expected_version": 2,
    }
    invalid_qr = {**pickup_payload, "qr_payload": "x" * 40}
    assert client.post(pickup_url, json=invalid_qr, headers=headers).status_code == 422
    pickup = client.post(pickup_url, json=pickup_payload, headers=headers)
    assert pickup.status_code == 200
    assert pickup.json()["parcel_status"] == "collected_by_recipient"
    pickup_event = db_session.query(ParcelEvent).filter_by(
        client_event_id=UUID(pickup_event_id)
    ).one()
    assert pickup_event.station_session_id == UUID(distribution_session.json()["id"])
    assert (
        client.get(f"/api/v1/parcels/{ready_parcel.id}", headers=headers).json()["canonical_status"]
        == "COLLECTED_BY_RECIPIENT"
    )
    assert (
        client.post(
            f"/api/v1/station-sessions/{distribution_session.json()['id']}/close",
            headers=headers,
        ).status_code
        == 200
    )
    assert client.post(pickup_url, json=pickup_payload, headers=headers).json() == pickup.json()
    replay = {**pickup_payload, "client_event_id": str(uuid4())}
    assert client.post(pickup_url, json=replay, headers=headers).status_code == 409


def test_network_master_data_and_schedule_permissions(client, db_session):
    permissions = [
        Permission(key="network.manage", description="Manage network"),
        Permission(key="network.read", description="Read network"),
        Permission(key="schedule.manage", description="Manage schedules"),
    ]
    role = Role(key="network_admin_test", name="Network Admin", permissions=permissions)
    user = User(
        email="network-admin@example.test",
        full_name="Network Admin",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add(user)
    db_session.commit()
    headers = {"Authorization": f"Bearer {_token(client, user.email)}"}

    city = client.post(
        "/api/v1/service-cities",
        json={"code": "TRP", "name_en": "Tripoli", "name_ar": "طرابلس"},
        headers=headers,
    )
    assert city.status_code == 201
    zone = client.post(
        f"/api/v1/service-cities/{city.json()['id']}/zones",
        json={"code": "CTR", "name_en": "Central", "name_ar": "وسط"},
        headers=headers,
    )
    assert zone.status_code == 201
    station = client.post(
        "/api/v1/mobile-stations",
        json={
            "code": "MOB-1",
            "name": "Central Mobile",
            "zone_id": zone.json()["id"],
            "parcel_capacity": 80,
        },
        headers=headers,
    )
    assert station.status_code == 201
    schedule = client.post(
        f"/api/v1/mobile-stations/{station.json()['id']}/schedules",
        json={
            "service_type": "collection",
            "weekday": 1,
            "starts_at": "09:00:00",
            "ends_at": "12:00:00",
        },
        headers=headers,
    )
    assert schedule.status_code == 201
    assert (
        client.get("/api/v1/mobile-stations", headers=headers).json()[0]["zone_id"]
        == zone.json()["id"]
    )


def test_merchant_parcel_label_and_tenant_isolation(client, db_session):
    from app.models import Parcel

    manager_role = Role(
        key="merchant_manager_test",
        name="Merchant Manager",
        permissions=[Permission(key="merchant.manage", description="Manage merchants")],
    )
    manager = User(
        email="merchant-manager@example.test",
        full_name="Merchant Manager",
        password_hash=hash_password("correct-password"),
        roles=[manager_role],
    )
    parcel_read = Permission(key="parcel.read", description="Read parcels")
    parcel_create = Permission(key="parcel.create", description="Create parcels")
    customer_create = Permission(key="customer.create", description="Create customers")
    customer_read = Permission(key="customer.read", description="Read merchant customers")
    seller_role = Role(
        key="merchant_user_test",
        name="Merchant User",
        permissions=[
            parcel_create,
            parcel_read,
            customer_create,
            customer_read,
        ],
    )
    seller = User(
        email="seller@example.test",
        full_name="Seller",
        password_hash=hash_password("correct-password"),
        roles=[seller_role],
    )
    outsider = User(
        email="outsider@example.test",
        full_name="Outsider",
        password_hash=hash_password("correct-password"),
        roles=[
            Role(
                key="outsider_test",
                name="Outsider",
                permissions=[
                    parcel_read,
                    parcel_create,
                    customer_read,
                ],
            )
        ],
    )
    origin, destination = (
        Station(code="N-ORG", name="Origin"),
        Station(code="N-DST", name="Destination"),
    )
    city = ServiceCity(code="TRIPOLI-SUB", name_en="Tripoli", is_active=True)
    db_session.add_all([manager, seller, outsider, origin, destination, city])
    db_session.flush()
    zone_t01 = ServiceZone(city_id=city.id, code="T01", name_en="Central Tripoli")
    zone_t02 = ServiceZone(city_id=city.id, code="T02", name_en="Souq Al-Jumaa")
    db_session.add_all([zone_t01, zone_t02])
    db_session.commit()
    manager_headers = {"Authorization": f"Bearer {_token(client, manager.email)}"}
    seller_headers = {"Authorization": f"Bearer {_token(client, seller.email)}"}
    outsider_headers = {"Authorization": f"Bearer {_token(client, outsider.email)}"}
    merchant = client.post(
        "/api/v1/merchants", json={"code": "SHOP-1", "legal_name": "Shop"}, headers=manager_headers
    ).json()
    assert (
        client.post(
            f"/api/v1/merchants/{merchant['id']}/users",
            json={"user_id": str(seller.id)},
            headers=manager_headers,
        ).status_code
        == 204
    )
    seller_identity = client.get("/api/v1/auth/me", headers=seller_headers)
    assert seller_identity.status_code == 200, seller_identity.text
    assert seller_identity.json()["merchant_ids"] == [merchant["id"]]
    merchant_stations = client.get(
        f"/api/v1/merchants/{merchant['id']}/stations", headers=seller_headers
    )
    assert merchant_stations.status_code == 200
    assert merchant_stations.json() == []
    assert (
        client.get(
            f"/api/v1/merchants/{merchant['id']}/stations", headers=outsider_headers
        ).status_code
        == 404
    )
    today = datetime.now(UTC).date()
    plan = SubscriptionPlan(
        code="TEST-MERCHANT-PLAN",
        name="Test merchant plan",
        version=1,
        currency="LYD",
        monthly_fee_minor=0,
        parcel_allowance=20,
        rules={},
        status="active",
        created_by=manager.id,
        approved_by=manager.id,
        effective_from=today,
    )
    db_session.add(plan)
    db_session.flush()
    db_session.add(
        MerchantSubscription(
            merchant_id=UUID(merchant["id"]),
            plan_id=plan.id,
            starts_on=today,
            ends_on=today + timedelta(days=30),
            status="active",
            created_by=manager.id,
        )
    )
    db_session.commit()
    saved_subscription = db_session.query(MerchantSubscription).one()
    assert saved_subscription.status == "active"
    assert saved_subscription.merchant_id == UUID(merchant["id"])
    assert saved_subscription.starts_on <= today <= saved_subscription.ends_on
    summary_url = f"/api/v1/merchants/{merchant['id']}/account-summary"
    summary = client.get(summary_url, headers=seller_headers)
    assert summary.status_code == 200, summary.text
    assert summary.json()["subscription"]["plan_code"] == "TEST-MERCHANT-PLAN"
    assert summary.json()["current_month_usage"] == 0
    assert summary.json()["invoices"] == []
    assert client.get(summary_url, headers=outsider_headers).status_code == 404
    sender = client.post("/api/v1/customers", json={"name": "Sender"}, headers=manager_headers)
    assert sender.status_code == 403
    sender_response = client.post(
        f"/api/v1/merchants/{merchant['id']}/customers",
        json={"name": "Sender", "phone": "0911111111"},
        headers=seller_headers,
    )
    assert sender_response.status_code == 201, sender_response.text
    sender = sender_response.json()
    recipient = client.post(
        f"/api/v1/merchants/{merchant['id']}/customers",
        json={"name": "Recipient", "phone": "0922222222"},
        headers=seller_headers,
    ).json()
    merchant_customers = client.get(
        f"/api/v1/merchants/{merchant['id']}/customers", headers=seller_headers
    )
    assert merchant_customers.status_code == 200
    assert merchant_customers.json()["total"] == 2
    assert {row["id"] for row in merchant_customers.json()["items"]} == {
        sender["id"],
        recipient["id"],
    }
    assert (
        client.get(
            f"/api/v1/merchants/{merchant['id']}/customers", headers=outsider_headers
        ).status_code
        == 404
    )
    unlinked_customer = client.post(
        "/api/v1/customers", json={"name": "Unlinked contact"}, headers=seller_headers
    ).json()
    visible_customers = client.get("/api/v1/customers", headers=seller_headers)
    assert visible_customers.status_code == 200
    assert {row["id"] for row in visible_customers.json()} == {sender["id"], recipient["id"]}
    assert client.get("/api/v1/customers", headers=outsider_headers).json() == []
    unlinked_parcel = client.post(
        "/api/v1/parcels",
        json={
            "merchant_id": merchant["id"],
            "sender_id": unlinked_customer["id"],
            "recipient_id": recipient["id"],
            "origin_station_id": str(origin.id),
            "destination_station_id": str(destination.id),
        },
        headers=seller_headers,
    )
    assert unlinked_parcel.status_code == 404
    assert unlinked_parcel.json()["detail"] == "merchant_customer_not_found"
    parcel = client.post(
        "/api/v1/parcels",
        json={
            "merchant_id": merchant["id"],
            "tracking_number": "=SUM(1,1)",
            "destination_zone_id": str(zone_t01.id),
            "sender_id": sender["id"],
            "recipient_id": recipient["id"],
            "origin_station_id": str(origin.id),
            "destination_station_id": str(destination.id),
            "items": [{"description": "Book", "quantity": 2}],
        },
        headers=seller_headers,
    )
    assert parcel.status_code == 201, parcel.text
    assert parcel.json()["tracking_number"] == "=SUM(1,1)"
    bulk_url = f"/api/v1/merchants/{merchant['id']}/parcels/bulk"
    bulk_row = {
        "sender_id": sender["id"],
        "recipient_id": recipient["id"],
        "origin_station_id": str(origin.id),
        "destination_station_id": str(destination.id),
        "destination_zone_id": str(zone_t02.id),
    }
    mismatch = client.post(
        bulk_url,
        json={"parcels": [bulk_row, {**bulk_row, "merchant_id": str(UUID(int=999))}]},
        headers=seller_headers,
    )
    assert mismatch.status_code == 422
    assert db_session.query(Parcel).count() == 1
    bulk = client.post(
        bulk_url,
        json={"parcels": [bulk_row, {**bulk_row, "special_handling_notes": "Fragile"}]},
        headers=seller_headers,
    )
    assert bulk.status_code == 201, bulk.text
    assert bulk.json()["count"] == 2
    assert len(bulk.json()["parcels"]) == 2
    assert all(row["merchant_id"] == merchant["id"] for row in bulk.json()["parcels"])
    assert db_session.query(Parcel).count() == 3
    assert {row["destination_zone_id"] for row in bulk.json()["parcels"]} == {str(zone_t02.id)}
    summary_after_usage = client.get(summary_url, headers=seller_headers)
    assert summary_after_usage.status_code == 200
    assert summary_after_usage.json()["current_month_usage"] == 3
    assert summary_after_usage.json()["invoices"] == []
    merchant_parcels_url = f"/api/v1/merchants/{merchant['id']}/parcels"
    parcel_page = client.get(merchant_parcels_url, headers=seller_headers)
    assert parcel_page.status_code == 200, parcel_page.text
    assert parcel_page.json()["total"] == 3
    assert len(parcel_page.json()["items"]) == 3
    assert parcel_page.json()["items"][0]["canonical_status"] == "BOOKED"
    assert str(parcel.json()["id"]) in {row["id"] for row in parcel_page.json()["items"]}
    assert "sender_id" not in parcel_page.json()["items"][0]
    limited_page = client.get(merchant_parcels_url + "?limit=1", headers=seller_headers)
    assert limited_page.json()["total"] == 3
    assert len(limited_page.json()["items"]) == 1
    assert client.get(merchant_parcels_url, headers=outsider_headers).status_code == 404
    shipment_export = client.get(
        merchant_parcels_url + "/export.csv?limit=10", headers=seller_headers
    )
    assert shipment_export.status_code == 200
    assert shipment_export.headers["content-type"].startswith("text/csv")
    assert shipment_export.headers["cache-control"] == "no-store"
    assert shipment_export.content.startswith(b"\xef\xbb\xbf")
    export_text = shipment_export.content.decode("utf-8-sig")
    assert "tracking_number,status,version,created_at" in export_text
    assert "'=SUM(1,1)" in export_text
    assert "sender_id" not in export_text and sender["id"] not in export_text
    assert (
        client.get(merchant_parcels_url + "/export.csv", headers=outsider_headers).status_code
        == 404
    )
    invalid_limit_export = client.get(
        merchant_parcels_url + "/export.csv?limit=2001", headers=seller_headers
    )
    assert invalid_limit_export.status_code == 422
    label = client.get(f"/api/v1/parcels/{parcel.json()['id']}/label", headers=seller_headers)
    assert label.status_code == 200
    assert label.json()["qr_payload"] == parcel.json()["tracking_number"]
    assert (
        client.get(f"/api/v1/parcels/{parcel.json()['id']}", headers=outsider_headers).status_code
        == 404
    )
    denied_bulk = client.post(bulk_url, json={"parcels": [bulk_row]}, headers=outsider_headers)
    assert denied_bulk.status_code == 404
