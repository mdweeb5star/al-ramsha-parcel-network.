from app.core.config import Settings
from app.core.security import hash_password
from app.models import Customer, Parcel, Permission, Role, Station, User


def test_customer_registration_verification_and_private_parcel_list(
    client, db_session, monkeypatch
):
    import app.api.v1.auth as auth_api

    settings = Settings(
        brevo_api_key="test-api-key",
        password_reset_from_email="no-reply@example.test",
        password_reset_base_url="https://app.example.test",
    )
    monkeypatch.setattr(auth_api, "get_settings", lambda: settings)
    sent = []

    def capture_email(_settings, recipient, token):
        sent.append((recipient, token))

    monkeypatch.setattr(auth_api, "send_customer_verification_email", capture_email)

    customer_role = Role(
        key="individual_customer",
        name="Individual Customer",
        permissions=[
            Permission(
                key="customer.self.read",
                description="Read linked customer parcels",
            )
        ],
    )
    customer = Customer(name="Test Customer", email="customer@example.test")
    other = Customer(name="Other Customer", email="other@example.test")
    origin = Station(code="CUST-O", name="Origin")
    destination = Station(code="CUST-D", name="Destination")
    db_session.add_all([customer_role, customer, other, origin, destination])
    db_session.flush()
    db_session.add_all(
        [
            Parcel(
                tracking_number="CUSTOMER-SENT",
                sender_id=customer.id,
                recipient_id=other.id,
                origin_station_id=origin.id,
                destination_station_id=destination.id,
            ),
            Parcel(
                tracking_number="CUSTOMER-RECEIVED",
                sender_id=other.id,
                recipient_id=customer.id,
                origin_station_id=origin.id,
                destination_station_id=destination.id,
            ),
            Parcel(
                tracking_number="CUSTOMER-PRIVATE",
                sender_id=other.id,
                recipient_id=other.id,
                origin_station_id=origin.id,
                destination_station_id=destination.id,
            ),
        ]
    )
    db_session.commit()

    requested = client.post(
        "/api/v1/auth/customer/register",
        json={
            "email": " CUSTOMER@example.test ",
            "full_name": "Verified Customer",
            "password": "a-secure-customer-password",
        },
    )
    assert requested.status_code == 200
    assert requested.json()["message"].startswith("If an eligible customer")
    assert len(sent) == 1
    assert sent[0][0] == customer.email
    assert db_session.query(User).filter_by(customer_id=customer.id).first() is None

    verified = client.post(
        "/api/v1/auth/customer/verify", json={"token": sent[0][1]}
    )
    assert verified.status_code == 200
    assert (
        client.post("/api/v1/auth/customer/verify", json={"token": sent[0][1]}).status_code
        == 400
    )
    user = db_session.query(User).filter_by(customer_id=customer.id).one()
    assert user.email == customer.email
    assert "individual_customer" in {role.key for role in user.roles}

    login = client.post(
        "/api/v1/auth/token",
        data={"username": customer.email, "password": "a-secure-customer-password"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    identity = client.get("/api/v1/auth/me", headers=headers)
    assert identity.status_code == 200
    assert identity.json()["workspaces"] == ["customer"]

    parcels = client.get("/api/v1/customers/me/parcels", headers=headers)
    assert parcels.status_code == 200
    assert parcels.json()["total"] == 2
    assert {item["tracking_number"] for item in parcels.json()["items"]} == {
        "CUSTOMER-SENT",
        "CUSTOMER-RECEIVED",
    }
    assert "customer@example.test" not in parcels.text
    assert "CUSTOMER-PRIVATE" not in parcels.text


def test_customer_registration_response_does_not_disclose_ineligible_email(
    client, db_session, monkeypatch
):
    import app.api.v1.auth as auth_api

    monkeypatch.setattr(
        auth_api,
        "get_settings",
        lambda: Settings(
            brevo_api_key="test-api-key",
            password_reset_from_email="no-reply@example.test",
            password_reset_base_url="https://app.example.test",
        ),
    )
    sent = []
    monkeypatch.setattr(
        auth_api,
        "send_customer_verification_email",
        lambda *args: sent.append(args),
    )
    user = User(
        email="already-used@example.test",
        full_name="Existing Account",
        password_hash=hash_password("a-secure-account-password"),
    )
    db_session.add_all(
        [
            Customer(name="No email match"),
            Customer(name="Duplicate A", email="duplicate@example.test"),
            Customer(name="Duplicate B", email="duplicate@example.test"),
            Customer(name="Existing", email="already-used@example.test"),
            user,
        ]
    )
    db_session.commit()

    responses = [
        client.post(
            "/api/v1/auth/customer/register",
            json={
                "email": email,
                "full_name": "Attacker",
                "password": "a-secure-customer-password",
            },
        )
        for email in (
            "missing@example.test",
            "duplicate@example.test",
            "already-used@example.test",
        )
    ]
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["message"] for response in responses}) == 1
    assert sent == []
