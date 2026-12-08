from uuid import uuid4

from sqlalchemy import select

from app.core.security import hash_password
from app.models import (
    CodTransaction,
    Customer,
    FinanceConfiguration,
    FinancialAccount,
    FinancialJournal,
    FinancialJournalLine,
    Merchant,
    Parcel,
    Permission,
    Role,
    Station,
    User,
)


def _finance_user(client, db_session, email):
    permissions = []
    for key in ("finance.post", "finance.approve", "finance.read"):
        row = db_session.scalar(select(Permission).where(Permission.key == key))
        if row is None:
            row = Permission(key=key, description=key)
            db_session.add(row)
        permissions.append(row)
    user = User(
        email=email,
        full_name=email,
        password_hash=hash_password("correct-password"),
        roles=[
            Role(
                key=f"settlement-{uuid4().hex[:8]}",
                name="Settlement",
                permissions=permissions,
            )
        ],
    )
    db_session.add(user)
    db_session.commit()
    response = client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "correct-password"},
    )
    return user, {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_cod_settlement_requires_reconciliation_and_posts_balanced_ledger(
    client, db_session
):
    maker, maker_headers = _finance_user(client, db_session, "settlement-maker@example.test")
    checker, checker_headers = _finance_user(client, db_session, "settlement-checker@example.test")
    merchant = Merchant(code="SETTLE-TEST", legal_name="Settlement Test Merchant")
    station = Station(code="SETTLE-ST", name="Settlement Test Station")
    sender = Customer(name="Settlement Sender")
    recipient = Customer(name="Settlement Recipient")
    db_session.add_all([merchant, station, sender, recipient])
    db_session.flush()
    cash = FinancialAccount(
        code="SETTLEMENT_TEST_CASH",
        name="Settlement test cash",
        account_type="asset",
        currency="LYD",
    )
    equity = FinancialAccount(
        code="SETTLEMENT_TEST_EQUITY",
        name="Settlement test opening funds",
        account_type="equity",
        currency="LYD",
    )
    payable = FinancialAccount(
        code="MERCHANT_COD_PAYABLE",
        name="Merchant COD payable",
        account_type="liability",
        currency="LYD",
        merchant_id=merchant.id,
    )
    db_session.add_all([cash, payable, equity])
    db_session.flush()
    opening_funds = FinancialJournal(
        idempotency_key=f"settlement-test-funding:{uuid4()}",
        reference_type="test_funding",
        reference_id=None,
        currency="LYD",
        description="Settlement test opening funds",
        posted_by=maker.id,
        lines=[
            FinancialJournalLine(account_id=cash.id, side="debit", amount_minor=50_000),
            FinancialJournalLine(account_id=equity.id, side="credit", amount_minor=50_000),
        ],
    )
    db_session.add(opening_funds)
    parcel = Parcel(
        tracking_number="SETTLEMENT-TEST-PARCEL",
        sender_id=sender.id,
        recipient_id=recipient.id,
        origin_station_id=station.id,
        destination_station_id=station.id,
    )
    db_session.add(parcel)
    db_session.flush()
    cod = CodTransaction(
        parcel_id=parcel.id,
        merchant_id=merchant.id,
        expected_amount_minor=42_500,
        collected_amount_minor=42_500,
        currency="LYD",
        collection_method="cash",
        status="collected",
        collected_by=maker.id,
        created_by=maker.id,
    )
    db_session.add(cod)
    db_session.flush()
    cod_collection = FinancialJournal(
        idempotency_key=f"settlement-test-cod:{uuid4()}",
        reference_type="cod_collection",
        reference_id=str(cod.id),
        currency="LYD",
        description="Settlement test COD collection",
        posted_by=maker.id,
        lines=[
            FinancialJournalLine(account_id=cash.id, side="debit", amount_minor=42_500),
            FinancialJournalLine(account_id=payable.id, side="credit", amount_minor=42_500),
        ],
    )
    db_session.add(cod_collection)
    db_session.flush()
    cod.journal_id = cod_collection.id
    configuration = FinanceConfiguration(
        key="settlement_cash_accounts",
        version=1,
        value={"LYD": str(cash.id)},
        status="active",
        created_by=maker.id,
        approved_by=checker.id,
    )
    db_session.add(configuration)
    db_session.commit()

    payload = {"merchant_id": str(merchant.id), "cod_transaction_ids": [str(cod.id)]}
    not_reconciled = client.post("/api/v1/finance/settlements", json=payload, headers=maker_headers)
    assert not_reconciled.status_code == 409
    assert not_reconciled.json()["detail"] == "only_reconciled_merchant_cod_can_be_settled"

    cod.status = "reconciled"
    db_session.commit()
    created = client.post("/api/v1/finance/settlements", json=payload, headers=maker_headers)
    assert created.status_code == 201, created.text
    settlement = created.json()
    assert settlement["amount_minor"] == 42_500
    settlement_id = settlement["id"]

    self_approval = client.post(
        f"/api/v1/finance/settlements/{settlement_id}/approve", json={}, headers=maker_headers
    )
    assert self_approval.status_code == 409
    approved = client.post(
        f"/api/v1/finance/settlements/{settlement_id}/approve", json={}, headers=checker_headers
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"

    paid = client.post(
        f"/api/v1/finance/settlements/{settlement_id}/pay",
        json={"payment_reference": "SETTLEMENT-RECEIPT-1"},
        headers=checker_headers,
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"
    assert paid.json()["payment_reference"] == "SETTLEMENT-RECEIPT-1"
    db_session.refresh(cod)
    assert cod.status == "settled"

    journal = db_session.scalar(
        select(FinancialJournal).where(
            FinancialJournal.idempotency_key == f"settlement:{settlement_id}"
        )
    )
    lines = list(
        db_session.scalars(
            select(FinancialJournalLine).where(FinancialJournalLine.journal_id == journal.id)
        )
    )
    assert {(line.account_id, line.side, line.amount_minor) for line in lines} == {
        (payable.id, "debit", 42_500),
        (cash.id, "credit", 42_500),
    }
    trial_balance = client.get("/api/v1/finance/reports/trial-balance", headers=checker_headers)
    assert trial_balance.status_code == 200, trial_balance.text
    assert trial_balance.json()["totals_by_currency"]["LYD"] == {
        "debits_minor": 135_000,
        "credits_minor": 135_000,
    }
