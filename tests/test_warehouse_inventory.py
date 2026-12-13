from app.core.security import hash_password
from app.models import Customer, Parcel, Permission, Role, Station, User
from app.models.network import ServiceCity, ServiceZone
from app.models.parcel import ParcelStatus


def _authorized_headers(client, user):
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_inventory_lists_only_station_custody_states_and_hides_customer_data(client, db_session):
    origin = Station(code="INV-ORG", name="Inventory Origin")
    destination = Station(code="INV-DST", name="Inventory Destination")
    city = ServiceCity(code="INV-CITY", name_en="Inventory City")
    permission = Permission(
        key="warehouse.inventory.read", description="Read current station warehouse inventory"
    )
    role = Role(
        key="warehouse_inventory_test",
        name="Warehouse Inventory Test",
        permissions=[permission],
    )
    user = User(
        email="inventory-reader@example.test",
        full_name="Inventory Reader",
        password_hash=hash_password("correct-password"),
        station=origin,
        roles=[role],
    )
    sender = Customer(
        name="Sender", email="private-sender@example.test", phone="091000000"
    )
    recipient = Customer(
        name="Recipient", email="private-recipient@example.test", phone="092000000"
    )
    db_session.add_all([origin, destination, city, user, sender, recipient])
    db_session.flush()
    zone = ServiceZone(city_id=city.id, code="Z01", name_en="Zone One", name_ar="المنطقة الأولى")
    db_session.add(zone)
    db_session.flush()

    parcels = [
        Parcel(
            tracking_number=tracking,
            sender_id=sender.id,
            recipient_id=recipient.id,
            origin_station_id=origin.id,
            destination_station_id=destination.id,
            destination_zone_id=zone.id,
            status=parcel_status,
        )
        for tracking, parcel_status in (
            ("INV-ORIGIN", ParcelStatus.AT_ORIGIN_STATION.value),
            ("INV-SORTED", ParcelStatus.SORTED.value),
            ("INV-TRANSIT", ParcelStatus.IN_TRANSIT.value),
            ("INV-DEST", ParcelStatus.AT_DESTINATION_STATION.value),
        )
    ]
    db_session.add_all(parcels)
    db_session.commit()

    headers = _authorized_headers(client, user)
    result = client.get("/api/v1/warehouse/inventory", headers=headers)

    assert result.status_code == 200
    body = result.json()
    assert body["total"] == 2
    assert {item["tracking_number"] for item in body["items"]} == {"INV-ORIGIN", "INV-SORTED"}
    assert all(item["station_id"] == str(origin.id) for item in body["items"])
    assert body["status_counts"] == [
        {"status": "at_origin_station", "count": 1},
        {"status": "sorted", "count": 1},
    ]
    assert "private-sender@example.test" not in result.text
    assert "091000000" not in result.text

    filtered = client.get(
        "/api/v1/warehouse/inventory?status=sorted&limit=1&offset=0", headers=headers
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["tracking_number"] == "INV-SORTED"

    forbidden_station = client.get(
        f"/api/v1/warehouse/inventory?station_id={destination.id}", headers=headers
    )
    assert forbidden_station.status_code == 404


def test_inventory_requires_explicit_permission(client, db_session):
    role = Role(key="no_inventory_test", name="No Inventory Permission")
    user = User(
        email="no-inventory@example.test",
        full_name="No Inventory",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db_session.add(user)
    db_session.commit()
    headers = _authorized_headers(client, user)

    result = client.get("/api/v1/warehouse/inventory", headers=headers)

    assert result.status_code == 403
    assert result.json()["detail"] == "permission_denied"


def test_unassigned_operator_needs_explicit_network_scope(client, db_session):
    inventory_read = Permission(
        key="warehouse.inventory.read", description="Read current station warehouse inventory"
    )
    scoped_role = Role(
        key="warehouse_unassigned_test",
        name="Unassigned Warehouse Employee",
        permissions=[inventory_read],
    )
    scoped_user = User(
        email="unassigned-inventory@example.test",
        full_name="Unassigned Inventory Reader",
        password_hash=hash_password("correct-password"),
        roles=[scoped_role],
    )
    db_session.add(scoped_user)
    db_session.commit()
    scoped_headers = _authorized_headers(client, scoped_user)

    forbidden = client.get("/api/v1/warehouse/inventory", headers=scoped_headers)

    assert forbidden.status_code == 403
    assert forbidden.json()["detail"] == "station_assignment_required"

    network_read = Permission(
        key="warehouse.inventory.network.read", description="Read inventory across stations"
    )
    admin_role = Role(
        key="warehouse_network_admin_test",
        name="Warehouse Network Administrator",
        permissions=[inventory_read, network_read],
    )
    admin_user = User(
        email="network-inventory@example.test",
        full_name="Network Inventory Reader",
        password_hash=hash_password("correct-password"),
        roles=[admin_role],
    )
    db_session.add(admin_user)
    db_session.commit()
    admin_headers = _authorized_headers(client, admin_user)

    allowed = client.get("/api/v1/warehouse/inventory", headers=admin_headers)

    assert allowed.status_code == 200
    assert allowed.json()["total"] == 0
