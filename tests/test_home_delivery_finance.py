from calendar import monthrange
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.security import hash_password
from app.models import (
    Customer,
    DeliveryAttempt,
    FinanceConfiguration,
    FinancialAccount,
    FinancialJournal,
    FinancialJournalLine,
    HomeDeliveryPayment,
    MerchantHomeDeliveryCharge,
    MerchantSubscription,
    Parcel,
    ParcelEvent,
    Permission,
    Role,
    Station,
    SubscriptionPlan,
    User,
)


def _delivery_setup(client, db_session, *, with_finance_config, payer="recipient"):
    station = Station(code=f"HOME-{uuid4().hex[:6]}", name="Home Delivery Station")
    sender = Customer(name="Sender")
    recipient = Customer(name="Recipient")
    permission_keys = ["delivery.manage", "delivery.operate", "finance.read", "finance.post"]
    role = Role(
        key=f"home_delivery_test_{uuid4().hex[:6]}",
        name="Home Delivery Test Operator",
        permissions=[Permission(key=key, description=key) for key in permission_keys],
    )
    user = User(
        email=f"home-{uuid4().hex[:8]}@example.test",
        full_name="Home Delivery Operator",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    merchant = None
    if payer == "merchant":
        from app.models import Merchant

        merchant = Merchant(code=f"HOME-M-{uuid4().hex[:6]}", legal_name="Home Merchant")
        db_session.add(merchant)
    db_session.add_all([station, sender, recipient, user])
    db_session.flush()
    parcel = Parcel(
        tracking_number=f"HOME-{uuid4().hex[:10]}",
        merchant_id=merchant.id if merchant else None,
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=station.id,
        destination_station_id=station.id,
        status="at_destination_station",
        home_delivery_payer=payer,
    )
    db_session.add(parcel)
    if with_finance_config:
        cash = FinancialAccount(
            code="HOME_CASH",
            name="Home delivery cash",
            account_type="asset",
            currency="LYD",
        )
        revenue = FinancialAccount(
            code="HOME_REVENUE",
            name="Home delivery revenue",
            account_type="revenue",
            currency="LYD",
        )
        db_session.add_all([cash, revenue])
        db_session.flush()
        config_rows = [
            FinanceConfiguration(
                key="home_delivery_fee",
                version=1,
                value={
                    "amount_dinars": "10.000",
                    "currency": "LYD",
                    "recipient_collection": "at_door",
                },
                status="active",
                created_by=user.id,
                approved_by=user.id,
            ),
            FinanceConfiguration(
                key="home_delivery_cash_accounts",
                version=1,
                value={"LYD": str(cash.id)},
                status="active",
                created_by=user.id,
                approved_by=user.id,
            ),
            FinanceConfiguration(
                key="home_delivery_revenue_accounts",
                version=1,
                value={"LYD": str(revenue.id)},
                status="active",
                created_by=user.id,
                approved_by=user.id,
            ),
        ]
        db_session.add_all(config_rows)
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
    added = client.post(
        f"/api/v1/runs/{run_id}/parcels",
        json={"tracking_number": parcel.tracking_number, "expected_version": 1},
        headers=headers,
    )
    assert added.status_code == 200
    dispatched = client.post(
        f"/api/v1/runs/{run_id}/dispatch",
        json={"client_event_id": str(uuid4()), "expected_version": 2},
        headers=headers,
    )
    assert dispatched.status_code == 200
    return headers, run_id, parcel


def test_recipient_home_delivery_requires_recorded_payment_before_delivery(client, db_session):
    headers, run_id, parcel = _delivery_setup(client, db_session, with_finance_config=False)
    payload = {
        "client_event_id": str(uuid4()),
        "expected_parcel_version": 2,
        "outcome": "delivered",
        "proof_qr": "recipient-proof-token",
        "home_delivery_payment_method": "cash",
    }
    missing_method = dict(payload)
    missing_method.pop("home_delivery_payment_method")
    response = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt",
        json=missing_method,
        headers=headers,
    )
    assert response.status_code == 422
    response = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt", json=payload, headers=headers
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "active_home_delivery_fee_configuration_required"
    db_session.refresh(parcel)
    assert parcel.status == "out_for_delivery"
    assert db_session.scalar(select(HomeDeliveryPayment)) is None


def test_recipient_home_delivery_posts_ten_lyd_once_with_qr_delivery(client, db_session):
    headers, run_id, parcel = _delivery_setup(client, db_session, with_finance_config=True)
    event_id = str(uuid4())
    payload = {
        "client_event_id": event_id,
        "expected_parcel_version": 2,
        "outcome": "delivered",
        "proof_qr": "recipient-proof-token",
        "home_delivery_payment_method": "cash",
    }
    path = f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt"
    response = client.post(path, json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["parcel_status"] == "delivered"
    assert response.json()["home_delivery_fee_amount_dinars"] == "10.000"
    assert response.json()["home_delivery_fee_currency"] == "LYD"

    replay = client.post(path, json=payload, headers=headers)
    assert replay.status_code == 200
    assert replay.json()["home_delivery_fee_amount_dinars"] == "10.000"
    payment = db_session.scalar(
        select(HomeDeliveryPayment).where(HomeDeliveryPayment.parcel_id == parcel.id)
    )
    assert payment is not None
    assert payment.amount_minor == 10_000
    assert payment.payer_type == "recipient"
    delivery_event = db_session.scalar(
        select(ParcelEvent).where(ParcelEvent.client_event_id == UUID(event_id))
    )
    assert delivery_event is not None
    assert payment.delivery_event_id == delivery_event.id
    journal = db_session.get(FinancialJournal, payment.journal_id)
    assert journal is not None and journal.currency == "LYD"
    lines = list(
        db_session.scalars(
            select(FinancialJournalLine).where(FinancialJournalLine.journal_id == journal.id)
        )
    )
    assert sum(line.amount_minor for line in lines if line.side == "debit") == 10_000
    assert sum(line.amount_minor for line in lines if line.side == "credit") == 10_000
    assert len(list(db_session.scalars(select(DeliveryAttempt)))) == 1

    listed = client.get("/api/v1/finance/home-delivery-payments", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["amount_dinars"] == "10.000"


def test_failed_home_delivery_attempt_does_not_collect_fee(client, db_session):
    headers, run_id, parcel = _delivery_setup(client, db_session, with_finance_config=False)
    response = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt",
        json={
            "client_event_id": str(uuid4()),
            "expected_parcel_version": 2,
            "outcome": "failed",
            "failure_reason": "recipient_unavailable",
            "notes": "Recipient could not be reached.",
        },
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["parcel_status"] == "delivery_failed"
    assert db_session.scalar(select(HomeDeliveryPayment)) is None


def test_merchant_home_delivery_is_added_to_monthly_invoice_and_paid(client, db_session):
    headers, run_id, parcel = _delivery_setup(
        client, db_session, with_finance_config=True, payer="merchant"
    )
    payload = {
        "client_event_id": str(uuid4()),
        "expected_parcel_version": 2,
        "outcome": "delivered",
        "proof_qr": "merchant-payer-delivery-proof",
    }
    delivered = client.post(
        f"/api/v1/runs/{run_id}/parcels/{parcel.id}/attempt", json=payload, headers=headers
    )
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["home_delivery_fee_amount_dinars"] == "10.000"
    assert (
        db_session.scalar(
            select(HomeDeliveryPayment).where(HomeDeliveryPayment.parcel_id == parcel.id)
        )
        is None
    )
    charge = db_session.scalar(
        select(MerchantHomeDeliveryCharge).where(MerchantHomeDeliveryCharge.parcel_id == parcel.id)
    )
    assert charge is not None and charge.amount_minor == 10_000 and charge.invoice_id is None

    now = datetime.now(UTC).date()
    start = now.replace(day=1)
    end = now.replace(day=monthrange(now.year, now.month)[1])
    plan = SubscriptionPlan(
        code=f"HOME-PLAN-{uuid4().hex[:6]}",
        version=1,
        name="Monthly plan",
        currency="LYD",
        monthly_fee_minor=0,
        parcel_allowance=50,
        rules={},
        status="active",
        effective_from=start,
        created_by=charge.created_by,
        approved_by=charge.created_by,
    )
    db_session.add(plan)
    db_session.flush()
    subscription = MerchantSubscription(
        merchant_id=charge.merchant_id,
        plan_id=plan.id,
        starts_on=start,
        ends_on=end,
        status="active",
        created_by=charge.created_by,
    )
    receivable = FinancialAccount(
        code="MERCHANT_SUBSCRIPTION_RECEIVABLE",
        name="Merchant receivable",
        account_type="asset",
        currency="LYD",
        merchant_id=charge.merchant_id,
    )
    cash = FinancialAccount(
        code="SUBSCRIPTION_CASH",
        name="Subscription cash",
        account_type="asset",
        currency="LYD",
    )
    db_session.add_all([subscription, receivable, cash])
    db_session.flush()
    db_session.add(
        FinanceConfiguration(
            key="subscription_cash_accounts",
            version=1,
            value={"LYD": str(cash.id)},
            status="active",
            created_by=charge.created_by,
            approved_by=charge.created_by,
        )
    )
    db_session.commit()

    invoice_response = client.post(
        f"/api/v1/finance/subscriptions/{subscription.id}/invoices",
        json={"period_start": start.isoformat(), "period_end": end.isoformat()},
        headers=headers,
    )
    assert invoice_response.status_code == 201, invoice_response.text
    invoice = invoice_response.json()
    assert invoice["amount_minor"] == 10_000
    assert invoice["subscription_fee_minor"] == 0
    assert invoice["home_delivery_fees_minor"] == 10_000
    db_session.refresh(charge)
    assert charge.invoice_id == UUID(invoice["id"])

    payment = client.post(
        f"/api/v1/finance/invoices/{invoice['id']}/payments",
        json={"payment_reference": "RECEIPT-1", "payment_method": "cash"},
        headers=headers,
    )
    assert payment.status_code == 200, payment.text
    assert payment.json()["status"] == "paid"
