from datetime import UTC, datetime

from app.core.security import hash_password
from app.models import (
    Customer,
    FinanceConfiguration,
    Permission,
    Role,
    ServiceCity,
    ServiceZone,
    User,
)


def _headers(client, email):
    response = client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "correct-password"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _customer(db_session):
    role = Role(
        key="individual_customer",
        name="Individual Customer",
        permissions=[Permission(key="customer.self.read", description="Read own profile")],
    )
    customer = Customer(name="Customer Rate Test", email="rate-customer@example.test")
    city = ServiceCity(code="RATE-CITY", name_en="Rate City", is_active=True)
    db_session.add_all([role, customer, city])
    db_session.flush()
    origin = ServiceZone(
        city_id=city.id, code="ORIGIN", name_en="Origin Zone", is_active=True
    )
    destination = ServiceZone(
        city_id=city.id, code="DEST", name_en="Destination Zone", is_active=True
    )
    user = User(
        email=customer.email,
        full_name="Rate Customer",
        password_hash=hash_password("correct-password"),
        customer_id=customer.id,
        roles=[role],
    )
    db_session.add_all([origin, destination, user])
    db_session.commit()
    return user, origin, destination


def test_customer_quote_requires_approved_active_route_rate(client, db_session):
    _user, origin, destination = _customer(db_session)
    headers = _headers(client, "rate-customer@example.test")
    response = client.post(
        "/api/v1/customers/me/shipping-quotes",
        json={"origin_zone_id": str(origin.id), "destination_zone_id": str(destination.id)},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "active_customer_shipping_rates_required"


def test_customer_quote_uses_approved_city_zone_rate_without_posting_a_charge(
    client, db_session
):
    user, origin, destination = _customer(db_session)
    db_session.add(
        FinanceConfiguration(
            key="customer_shipping_rates",
            version=1,
            value={
                "currency": "LYD",
                "rates": [
                    {
                        "origin_city_code": "RATE-CITY",
                        "origin_zone_code": "ORIGIN",
                        "destination_city_code": "RATE-CITY",
                        "destination_zone_code": "DEST",
                        "amount_dinars": "12.500",
                    }
                ],
            },
            status="active",
            created_by=user.id,
            approved_by=user.id,
            created_at=datetime.now(UTC),
        )
    )
    db_session.commit()
    headers = _headers(client, "rate-customer@example.test")

    response = client.post(
        "/api/v1/customers/me/shipping-quotes",
        json={"origin_zone_id": str(origin.id), "destination_zone_id": str(destination.id)},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["amount_minor"] == 12_500
    assert response.json()["currency"] == "LYD"
    assert response.json()["rate_configuration_version"] == 1
    assert response.json()["origin_zone_code"] == "ORIGIN"
    assert response.json()["destination_zone_code"] == "DEST"
    assert db_session.query(FinanceConfiguration).count() == 1


def test_public_service_zone_list_only_contains_active_zones(client, db_session):
    _user, _origin, _destination = _customer(db_session)
    inactive_city = ServiceCity(code="INACTIVE-CITY", name_en="Inactive", is_active=False)
    db_session.add(inactive_city)
    db_session.flush()
    db_session.add(
        ServiceZone(
            city_id=inactive_city.id,
            code="HIDDEN",
            name_en="Hidden Zone",
            is_active=True,
        )
    )
    db_session.commit()

    response = client.get("/api/v1/public/service-zones")

    assert response.status_code == 200
    assert {item["zone_code"] for item in response.json()} == {"ORIGIN", "DEST"}
