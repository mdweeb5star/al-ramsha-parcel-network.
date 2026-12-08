from uuid import UUID, uuid4

from sqlalchemy import select

from app.core.security import hash_password
from app.models import (
    FinancialAccount,
    FinancialJournal,
    FinancialJournalLine,
    FinancialVoucher,
    Permission,
    Role,
    User,
)


def _auth(client, db, email, permissions):
    permission_rows = []
    for key in permissions:
        permission = db.scalar(select(Permission).where(Permission.key == key))
        if permission is None:
            permission = Permission(key=key, description=key)
            db.add(permission)
        permission_rows.append(permission)
    role = Role(
        key=f"voucher-{uuid4().hex[:8]}",
        name="Voucher test role",
        permissions=permission_rows,
    )
    user = User(
        email=email,
        full_name=email,
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    db.add(user)
    db.commit()
    response = client.post(
        "/api/v1/auth/token",
        data={"username": email, "password": "correct-password"},
    )
    return user, {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_expense_voucher_requires_independent_approval_and_posts_balanced_journal(
    client, db_session
):
    maker, maker_headers = _auth(
        client,
        db_session,
        "voucher-maker@example.test",
        ["finance.post", "finance.read", "finance.approve"],
    )
    checker, checker_headers = _auth(
        client,
        db_session,
        "voucher-checker@example.test",
        ["finance.approve", "finance.post", "finance.read"],
    )
    expense = FinancialAccount(
        code="TEST_OPERATING_EXPENSE",
        name="Operating expense",
        account_type="expense",
        currency="LYD",
    )
    cash = FinancialAccount(
        code="TEST_VOUCHER_CASH",
        name="Voucher cash",
        account_type="asset",
        currency="LYD",
    )
    equity = FinancialAccount(
        code="TEST_VOUCHER_EQUITY",
        name="Opening balance",
        account_type="equity",
        currency="LYD",
    )
    db_session.add_all([expense, cash, equity])
    db_session.flush()
    funding = FinancialJournal(
        idempotency_key=f"voucher-funding:{uuid4()}",
        reference_type="test_funding",
        reference_id=None,
        currency="LYD",
        description="Test opening funds",
        posted_by=maker.id,
        lines=[
            FinancialJournalLine(account_id=cash.id, side="debit", amount_minor=50_000),
            FinancialJournalLine(account_id=equity.id, side="credit", amount_minor=50_000),
        ],
    )
    db_session.add(funding)
    db_session.commit()

    created = client.post(
        "/api/v1/finance/vouchers",
        json={
            "kind": "operating_expense",
            "amount_minor": 1_250,
            "currency": "LYD",
            "description": "Approved test expense",
            "debit_account_id": str(expense.id),
            "credit_account_id": str(cash.id),
        },
        headers=maker_headers,
    )
    assert created.status_code == 201, created.text
    voucher_id = created.json()["id"]

    self_approval = client.post(
        f"/api/v1/finance/vouchers/{voucher_id}/approve",
        json={},
        headers=maker_headers,
    )
    assert self_approval.status_code == 409

    approved = client.post(
        f"/api/v1/finance/vouchers/{voucher_id}/approve",
        json={},
        headers=checker_headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert (
        client.post(
            f"/api/v1/finance/vouchers/{voucher_id}/approve",
            json={},
            headers=checker_headers,
        ).status_code
        == 200
    )

    paid = client.post(
        f"/api/v1/finance/vouchers/{voucher_id}/pay",
        json={"payment_reference": "CASH-VOUCHER-1"},
        headers=checker_headers,
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "paid"
    replay = client.post(
        f"/api/v1/finance/vouchers/{voucher_id}/pay",
        json={"payment_reference": "CASH-VOUCHER-1"},
        headers=checker_headers,
    )
    assert replay.status_code == 200
    voucher = db_session.get(FinancialVoucher, UUID(voucher_id))
    journal = db_session.get(FinancialJournal, voucher.journal_id)
    lines = list(
        db_session.scalars(
            select(FinancialJournalLine).where(FinancialJournalLine.journal_id == journal.id)
        )
    )
    assert sum(line.amount_minor for line in lines if line.side == "debit") == 1_250
    assert sum(line.amount_minor for line in lines if line.side == "credit") == 1_250
    report = client.get("/api/v1/finance/reports/trial-balance", headers=checker_headers)
    assert report.status_code == 200, report.text
    ly_totals = report.json()["totals_by_currency"]["LYD"]
    assert ly_totals == {"debits_minor": 51_250, "credits_minor": 51_250}


def test_exact_journal_reversal_requires_checker_and_preserves_balanced_history(client, db_session):
    maker, maker_headers = _auth(
        client,
        db_session,
        "reversal-maker@example.test",
        ["finance.reverse", "finance.read"],
    )
    checker, checker_headers = _auth(
        client,
        db_session,
        "reversal-checker@example.test",
        ["finance.reverse", "finance.post", "finance.read"],
    )
    asset = FinancialAccount(
        code="REVERSAL_TEST_CASH", name="Cash", account_type="asset", currency="LYD"
    )
    equity = FinancialAccount(
        code="REVERSAL_TEST_EQUITY", name="Equity", account_type="equity", currency="LYD"
    )
    db_session.add_all([asset, equity])
    db_session.flush()
    source = FinancialJournal(
        idempotency_key=f"reversal-source:{uuid4()}",
        reference_type="test_funding",
        reference_id=None,
        currency="LYD",
        description="Test cash funding",
        posted_by=maker.id,
        lines=[
            FinancialJournalLine(account_id=asset.id, side="debit", amount_minor=8_500),
            FinancialJournalLine(account_id=equity.id, side="credit", amount_minor=8_500),
        ],
    )
    db_session.add(source)
    db_session.commit()

    created = client.post(
        f"/api/v1/finance/journals/{source.id}/reversals",
        json={"reason": "Duplicate entry recorded in error"},
        headers=maker_headers,
    )
    assert created.status_code == 201, created.text
    reversal_id = created.json()["id"]
    assert (
        client.post(
            f"/api/v1/finance/reversals/{reversal_id}/approve",
            json={},
            headers=maker_headers,
        ).status_code
        == 409
    )

    approved = client.post(
        f"/api/v1/finance/reversals/{reversal_id}/approve",
        json={},
        headers=checker_headers,
    )
    assert approved.status_code == 200, approved.text
    posted = client.post(
        f"/api/v1/finance/reversals/{reversal_id}/post",
        json={"payment_reference": "REV-REFERENCE-1"},
        headers=checker_headers,
    )
    assert posted.status_code == 200, posted.text
    assert posted.json()["status"] == "posted"
    assert (
        client.post(
            f"/api/v1/finance/reversals/{reversal_id}/post",
            json={"payment_reference": "REV-REFERENCE-1"},
            headers=checker_headers,
        ).json()["status"]
        == "posted"
    )

    journal = db_session.get(FinancialJournal, UUID(posted.json()["reversal_journal_id"]))
    lines = list(
        db_session.scalars(
            select(FinancialJournalLine).where(FinancialJournalLine.journal_id == journal.id)
        )
    )
    assert {(line.account_id, line.side, line.amount_minor) for line in lines} == {
        (asset.id, "credit", 8_500),
        (equity.id, "debit", 8_500),
    }
    all_journals = list(db_session.scalars(select(FinancialJournal)))
    assert len(all_journals) == 2
