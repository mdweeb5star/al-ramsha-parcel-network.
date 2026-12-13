from datetime import UTC, datetime

from app.core.security import hash_password
from app.models.finance import FinancialAccount, FinancialJournal, FinancialJournalLine
from app.models.identity import Permission, Role, User


def test_general_ledger_filters_period_and_carries_opening_balance(client, db_session):
    permission = Permission(key="finance.read", description="Read finance reports")
    role = Role(key="ledger_reader", name="Ledger Reader", permissions=[permission])
    user = User(
        email="ledger-reader@example.test",
        full_name="Ledger Reader",
        password_hash=hash_password("correct-password"),
        roles=[role],
    )
    account = FinancialAccount(
        code="LEDGER-CASH",
        name="=Ledger cash account",
        account_type="asset",
        currency="LYD",
    )
    offset = FinancialAccount(
        code="LEDGER-OFFSET",
        name="Ledger offset account",
        account_type="equity",
        currency="LYD",
    )
    db_session.add_all([user, account, offset])
    db_session.flush()

    journal_rows = [
        ("opening", datetime(2026, 12, 31, 10, tzinfo=UTC), "debit", 1200),
        ("debit", datetime(2027, 1, 10, 10, tzinfo=UTC), "debit", 500),
        ("credit", datetime(2027, 1, 15, 10, tzinfo=UTC), "credit", 250),
        ("outside", datetime(2027, 2, 1, 10, tzinfo=UTC), "debit", 900),
    ]
    for key, posted_at, side, amount_minor in journal_rows:
        journal = FinancialJournal(
            idempotency_key=f"ledger-report-{key}",
            reference_type="test",
            reference_id=key,
            currency="LYD",
            description="=SUM(1,1)" if key == "debit" else f"Ledger report {key}",
            posted_by=user.id,
            posted_at=posted_at,
        )
        journal.lines = [
            FinancialJournalLine(account_id=account.id, side=side, amount_minor=amount_minor),
            FinancialJournalLine(
                account_id=offset.id,
                side="credit" if side == "debit" else "debit",
                amount_minor=amount_minor,
            ),
        ]
        db_session.add(journal)
    db_session.commit()

    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    path = "/api/v1/finance/reports/general-ledger"
    response = client.get(
        path,
        params={
            "account_id": str(account.id),
            "period_start": "2027-01-01",
            "period_end": "2027-01-31",
        },
        headers=headers,
    )
    assert response.status_code == 200
    report = response.json()
    assert report["opening_net_debit_minor"] == 1200
    assert report["period_debits_minor"] == 500
    assert report["period_credits_minor"] == 250
    assert report["closing_net_debit_minor"] == 1450
    assert report["total"] == 2
    assert [entry["running_net_debit_minor"] for entry in report["entries"]] == [1700, 1450]
    assert [entry["reference_id"] for entry in report["entries"]] == ["debit", "credit"]

    next_page = client.get(
        path,
        params={
            "account_id": str(account.id),
            "period_start": "2027-01-01",
            "period_end": "2027-01-31",
            "offset": 1,
            "limit": 1,
        },
        headers=headers,
    )
    assert next_page.status_code == 200
    assert len(next_page.json()["entries"]) == 1
    assert next_page.json()["entries"][0]["running_net_debit_minor"] == 1450

    trial_export = client.get(
        "/api/v1/finance/reports/trial-balance/export.csv",
        params={"period_start": "2027-01-01", "period_end": "2027-01-31"},
        headers=headers,
    )
    assert trial_export.status_code == 200
    assert trial_export.headers["content-type"].startswith("text/csv")
    assert trial_export.headers["cache-control"] == "no-store"
    assert trial_export.content.startswith(b"\xef\xbb\xbf")
    trial_csv = trial_export.content.decode("utf-8-sig")
    assert "account_id,account_code,account_name,account_type,currency" in trial_csv
    assert "'=Ledger cash account" in trial_csv
    assert "LEDGER-CASH" in trial_csv

    ledger_export = client.get(
        "/api/v1/finance/reports/general-ledger/export.csv",
        params={
            "account_id": str(account.id),
            "period_start": "2027-01-01",
            "period_end": "2027-01-31",
            "limit": 1,
        },
        headers=headers,
    )
    assert ledger_export.status_code == 200
    assert ledger_export.headers["cache-control"] == "no-store"
    ledger_csv = ledger_export.content.decode("utf-8-sig")
    assert "posted_at,journal_id,journal_line_id,reference_type,reference_id" in ledger_csv
    assert "'=SUM(1,1)" in ledger_csv
    assert ",debit,500,1700" in ledger_csv


def test_general_ledger_requires_permission_and_rejects_invalid_report_period(client, db_session):
    user = User(
        email="no-ledger-access@example.test",
        full_name="No Ledger Access",
        password_hash=hash_password("correct-password"),
    )
    db_session.add(user)
    db_session.commit()
    token = client.post(
        "/api/v1/auth/token",
        data={"username": user.email, "password": "correct-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    account = FinancialAccount(
        code="NO-LEDGER",
        name="Not visible",
        account_type="asset",
        currency="LYD",
    )
    db_session.add(account)
    db_session.commit()

    denied = client.get(
        "/api/v1/finance/reports/general-ledger",
        params={
            "account_id": str(account.id),
            "period_start": "2027-02-01",
            "period_end": "2027-01-01",
        },
        headers=headers,
    )
    assert denied.status_code == 403
    assert (
        client.get(
            "/api/v1/finance/reports/trial-balance/export.csv", headers=headers
        ).status_code
        == 403
    )

    authorized_user = User(
        email="ledger-access@example.test",
        full_name="Ledger Access",
        password_hash=hash_password("correct-password"),
        roles=[Role(
            key="ledger_access",
            name="Ledger Access",
            permissions=[Permission(key="finance.read", description="Read finance reports")],
        )],
    )
    db_session.add(authorized_user)
    db_session.commit()
    authorized_token = client.post(
        "/api/v1/auth/token",
        data={"username": authorized_user.email, "password": "correct-password"},
    ).json()["access_token"]
    invalid_period = client.get(
        "/api/v1/finance/reports/general-ledger",
        params={
            "account_id": str(account.id),
            "period_start": "2027-02-01",
            "period_end": "2027-01-01",
        },
        headers={"Authorization": f"Bearer {authorized_token}"},
    )
    assert invalid_period.status_code == 422
