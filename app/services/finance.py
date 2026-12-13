import logging
import uuid
from calendar import monthrange
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

from fastapi import HTTPException
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.driver import DeliveryRun, DeliveryRunParcel
from app.models.finance import (
    CashHandover,
    CashHandoverItem,
    CodTransaction,
    FinanceConfiguration,
    FinancialAccount,
    FinancialJournal,
    FinancialJournalLine,
    FinancialVoucher,
    HomeDeliveryPayment,
    JournalReversal,
    MerchantHomeDeliveryCharge,
    MerchantSettlement,
    MerchantSubscription,
    SettlementItem,
    SubscriptionInvoice,
    SubscriptionPlan,
    SubscriptionUsage,
)
from app.models.identity import User
from app.models.network import Merchant, ServiceCity, ServiceZone
from app.models.parcel import Parcel
from app.schemas.finance import (
    CashHandoverCreate,
    CodCollect,
    CodExpectedCreate,
    FinanceConfigurationCreate,
    FinancialAccountCreate,
    FinancialVoucherCreate,
    JournalCreate,
    SettlementCreate,
    SubscriptionPlanCreate,
)

logger = logging.getLogger(__name__)


def _commit(db: Session, row):
    try:
        db.commit()
        db.refresh(row)
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        db.rollback()
        logger.error("Financial transaction rejected by database constraint %s", constraint)
        raise HTTPException(409, "duplicate_or_invalid_financial_record") from None
    return row


def _flush(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        db.rollback()
        logger.error("Financial transaction rejected by database constraint %s", constraint)
        raise HTTPException(409, "duplicate_or_invalid_financial_record") from None


def create_configuration(db: Session, user: User, payload: FinanceConfigurationCreate):
    latest = db.scalar(
        select(FinanceConfiguration)
        .where(FinanceConfiguration.key == payload.key)
        .order_by(FinanceConfiguration.version.desc())
    )
    row = FinanceConfiguration(
        key=payload.key,
        version=(latest.version + 1) if latest else 1,
        value=payload.value,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        created_by=user.id,
    )
    db.add(row)
    return _commit(db, row)


def activate_configuration(db: Session, user: User, config_id: uuid.UUID, expected_version: int):
    row = db.scalar(
        select(FinanceConfiguration).where(FinanceConfiguration.id == config_id).with_for_update()
    )
    if row is None:
        raise HTTPException(404, "finance_configuration_not_found")
    if row.status != "draft":
        raise HTTPException(409, "configuration_not_draft")
    if row.version != expected_version:
        raise HTTPException(409, "stale_finance_configuration")
    if row.created_by == user.id:
        raise HTTPException(409, "maker_checker_required")
    if row.effective_to and row.effective_from and row.effective_to < row.effective_from:
        raise HTTPException(422, "invalid_effective_window")
    if row.key == "home_delivery_fee":
        try:
            fee_dinars = Decimal(str(row.value["amount_dinars"]))
        except (KeyError, InvalidOperation, TypeError):
            raise HTTPException(422, "home_delivery_fee_amount_dinars_required") from None
        if (
            row.value.get("currency") != "LYD"
            or not fee_dinars.is_finite()
            or fee_dinars <= 0
            or fee_dinars.as_tuple().exponent < -3
            or row.value.get("recipient_collection") != "at_door"
        ):
            raise HTTPException(422, "invalid_home_delivery_fee_configuration")
    if row.key == "customer_shipping_rates":
        rates = row.value.get("rates") if isinstance(row.value, dict) else None
        if (
            not isinstance(rates, list)
            or not rates
            or row.value.get("currency") != "LYD"
        ):
            raise HTTPException(422, "invalid_customer_shipping_rate_configuration")
        seen_routes: set[tuple[str, str, str, str]] = set()
        for rate in rates:
            if not isinstance(rate, dict):
                raise HTTPException(422, "invalid_customer_shipping_rate_configuration")
            origin_city = str(rate.get("origin_city_code", "")).strip().upper()
            origin_zone = str(rate.get("origin_zone_code", "")).strip().upper()
            destination_city = str(rate.get("destination_city_code", "")).strip().upper()
            destination_zone = str(rate.get("destination_zone_code", "")).strip().upper()
            route = (origin_city, origin_zone, destination_city, destination_zone)
            try:
                amount_dinars = Decimal(str(rate["amount_dinars"]))
            except (KeyError, InvalidOperation, TypeError):
                raise HTTPException(422, "invalid_customer_shipping_rate_configuration") from None
            if (
                not all(route)
                or route in seen_routes
                or not amount_dinars.is_finite()
                or amount_dinars <= 0
                or amount_dinars.as_tuple().exponent < -3
            ):
                raise HTTPException(422, "invalid_customer_shipping_rate_configuration")
            seen_routes.add(route)
            origin_exists = db.scalar(
                select(ServiceZone.id)
                .join(ServiceCity, ServiceCity.id == ServiceZone.city_id)
                .where(
                    ServiceCity.code == origin_city,
                    ServiceCity.is_active.is_(True),
                    ServiceZone.code == origin_zone,
                    ServiceZone.is_active.is_(True),
                )
            )
            destination_exists = db.scalar(
                select(ServiceZone.id)
                .join(ServiceCity, ServiceCity.id == ServiceZone.city_id)
                .where(
                    ServiceCity.code == destination_city,
                    ServiceCity.is_active.is_(True),
                    ServiceZone.code == destination_zone,
                    ServiceZone.is_active.is_(True),
                )
            )
            if origin_exists is None or destination_exists is None:
                raise HTTPException(422, "customer_shipping_rate_route_not_found")
    account_type = (
        "revenue"
        if row.key in {"subscription_revenue_accounts", "home_delivery_revenue_accounts"}
        else "asset"
    )
    if row.key in {
        "cod_cash_accounts",
        "settlement_cash_accounts",
        "subscription_cash_accounts",
        "subscription_revenue_accounts",
        "home_delivery_cash_accounts",
        "home_delivery_revenue_accounts",
    }:
        if not row.value or any(not isinstance(k, str) or len(k) != 3 for k in row.value):
            raise HTTPException(422, "currency_account_mapping_required")
        for account_id in row.value.values():
            try:
                account_uuid = uuid.UUID(str(account_id))
            except (ValueError, TypeError, AttributeError):
                raise HTTPException(422, "active_mapped_account_required") from None
            account = db.get(FinancialAccount, account_uuid)
            if account is None or account.account_type != account_type or not account.is_active:
                raise HTTPException(422, "active_mapped_account_required")
            currency = next(k for k, v in row.value.items() if v == account_id)
            if account.currency != currency:
                raise HTTPException(422, "account_currency_mapping_mismatch")
    row.status = "active"
    row.approved_by = user.id
    return _commit(db, row)


def create_account(db: Session, payload: FinancialAccountCreate):
    if payload.merchant_id and db.get(Merchant, payload.merchant_id) is None:
        raise HTTPException(404, "merchant_not_found")
    row = FinancialAccount(**payload.model_dump())
    db.add(row)
    return _commit(db, row)


def post_journal(db: Session, user: User, payload: JournalCreate):
    prior = db.scalar(
        select(FinancialJournal)
        .options(selectinload(FinancialJournal.lines))
        .where(FinancialJournal.idempotency_key == payload.idempotency_key)
    )
    if prior:
        existing_lines = sorted(
            (line.account_id, line.side, line.amount_minor) for line in prior.lines
        )
        requested_lines = sorted(
            (line.account_id, line.side, line.amount_minor) for line in payload.lines
        )
        if (
            prior.reference_type == payload.reference_type
            and prior.reference_id == payload.reference_id
            and prior.currency == payload.currency
            and prior.description == payload.description
            and existing_lines == requested_lines
        ):
            return prior
        raise HTTPException(409, "financial_idempotency_key_conflict")
    debit = sum(line.amount_minor for line in payload.lines if line.side == "debit")
    credit = sum(line.amount_minor for line in payload.lines if line.side == "credit")
    if debit != credit:
        raise HTTPException(422, "journal_not_balanced")
    account_ids = {line.account_id for line in payload.lines}
    accounts = list(
        db.scalars(
            select(FinancialAccount).where(FinancialAccount.id.in_(account_ids)).with_for_update()
        )
    )
    by_id = {account.id: account for account in accounts}
    if len(by_id) != len(account_ids):
        raise HTTPException(422, "financial_account_not_found")
    if any(not a.is_active or a.currency != payload.currency for a in accounts):
        raise HTTPException(422, "active_same_currency_accounts_required")
    _check_account_balances(db, accounts, payload.lines)
    journal = FinancialJournal(
        idempotency_key=payload.idempotency_key,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        currency=payload.currency,
        description=payload.description,
        posted_by=user.id,
        lines=[FinancialJournalLine(**line.model_dump()) for line in payload.lines],
    )
    db.add(journal)
    return _commit(db, journal)


def list_reversals(db: Session):
    return list(
        db.scalars(
            select(JournalReversal).order_by(JournalReversal.created_at.desc()).limit(200)
        )
    )


def request_journal_reversal(
    db: Session, user: User, source_journal_id: uuid.UUID, reason: str
):
    source = db.scalar(
        select(FinancialJournal)
        .options(selectinload(FinancialJournal.lines))
        .where(FinancialJournal.id == source_journal_id)
    )
    if source is None:
        raise HTTPException(404, "financial_journal_not_found")
    if source.reference_type == "journal_reversal":
        raise HTTPException(409, "reversal_of_reversal_not_supported")
    existing = db.scalar(
        select(JournalReversal).where(JournalReversal.source_journal_id == source.id)
    )
    if existing:
        if existing.reason != reason:
            raise HTTPException(409, "journal_reversal_already_requested")
        return existing
    row = JournalReversal(source_journal_id=source.id, reason=reason, created_by=user.id)
    db.add(row)
    return _commit(db, row)


def approve_journal_reversal(db: Session, user: User, reversal_id: uuid.UUID):
    row = db.scalar(
        select(JournalReversal)
        .where(JournalReversal.id == reversal_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "journal_reversal_not_found")
    if row.status == "approved" or row.status == "posted":
        if row.approved_by != user.id:
            raise HTTPException(409, "reversal_already_approved_by_another_user")
        return row
    if row.status != "draft":
        raise HTTPException(409, "journal_reversal_not_draft")
    if row.created_by == user.id:
        raise HTTPException(409, "maker_checker_required")
    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.now(UTC)
    return _commit(db, row)


def post_journal_reversal(
    db: Session, user: User, reversal_id: uuid.UUID, payment_reference: str
):
    row = db.scalar(
        select(JournalReversal)
        .where(JournalReversal.id == reversal_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "journal_reversal_not_found")
    if row.status == "posted":
        if row.payment_reference != payment_reference:
            raise HTTPException(409, "reversal_reference_conflict")
        return row
    if row.status != "approved":
        raise HTTPException(409, "journal_reversal_not_approved")
    if row.created_by == user.id:
        raise HTTPException(409, "maker_checker_required")
    source = db.scalar(
        select(FinancialJournal)
        .options(selectinload(FinancialJournal.lines))
        .where(FinancialJournal.id == row.source_journal_id)
    )
    if source is None:
        raise HTTPException(404, "financial_journal_not_found")
    if db.scalar(
        select(FinancialJournal).where(
            FinancialJournal.idempotency_key == f"journal-reversal:{row.id}"
        )
    ):
        raise HTTPException(409, "reversal_journal_exists_without_request_link")
    reversing_lines = [
        FinancialJournalLine(
            account_id=line.account_id,
            side="credit" if line.side == "debit" else "debit",
            amount_minor=line.amount_minor,
        )
        for line in source.lines
    ]
    account_ids = {line.account_id for line in reversing_lines}
    accounts = list(
        db.scalars(select(FinancialAccount).where(FinancialAccount.id.in_(account_ids)))
    )
    if len(accounts) != len(account_ids):
        raise HTTPException(409, "reversal_source_accounts_unavailable")
    _check_account_balances(db, accounts, reversing_lines)
    journal = FinancialJournal(
        idempotency_key=f"journal-reversal:{row.id}",
        reference_type="journal_reversal",
        reference_id=str(row.id),
        currency=source.currency,
        description=f"Exact reversal of {source.id}: {row.reason}"[:500],
        posted_by=user.id,
        lines=reversing_lines,
    )
    db.add(journal)
    db.flush()
    row.status = "posted"
    row.posted_by = user.id
    row.payment_reference = payment_reference
    row.reversal_journal_id = journal.id
    row.posted_at = datetime.now(UTC)
    return _commit(db, row)


def create_voucher(db: Session, user: User, payload: FinancialVoucherCreate) -> FinancialVoucher:
    debit = db.get(FinancialAccount, payload.debit_account_id)
    credit = db.get(FinancialAccount, payload.credit_account_id)
    if (
        debit is None
        or credit is None
        or not debit.is_active
        or not credit.is_active
        or debit.currency != payload.currency
        or credit.currency != payload.currency
        or debit.account_type != "expense"
        or credit.account_type != "asset"
        or debit.id == credit.id
    ):
        raise HTTPException(422, "active_expense_and_cash_accounts_required")
    if payload.driver_id is not None and db.get(User, payload.driver_id) is None:
        raise HTTPException(404, "driver_not_found")
    row = FinancialVoucher(
        code=f"FV-{uuid.uuid4().hex[:12].upper()}",
        kind=payload.kind,
        amount_minor=payload.amount_minor,
        currency=payload.currency,
        description=payload.description,
        debit_account_id=debit.id,
        credit_account_id=credit.id,
        driver_id=payload.driver_id,
        proposed_by=user.id,
    )
    db.add(row)
    return _commit(db, row)


def approve_voucher(db: Session, user: User, voucher_id: uuid.UUID) -> FinancialVoucher:
    row = db.scalar(
        select(FinancialVoucher).where(FinancialVoucher.id == voucher_id).with_for_update()
    )
    if row is None:
        raise HTTPException(404, "financial_voucher_not_found")
    if row.status == "approved" and row.approved_by == user.id:
        return row
    if row.status != "draft" or row.proposed_by == user.id:
        raise HTTPException(409, "voucher_approval_not_allowed")
    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.now(UTC)
    return _commit(db, row)


def pay_voucher(
    db: Session, user: User, voucher_id: uuid.UUID, payment_reference: str
) -> FinancialVoucher:
    row = db.scalar(
        select(FinancialVoucher).where(FinancialVoucher.id == voucher_id).with_for_update()
    )
    if row is None:
        raise HTTPException(404, "financial_voucher_not_found")
    if row.status == "paid":
        if row.payment_reference == payment_reference and row.paid_by == user.id:
            return row
        raise HTTPException(409, "voucher_already_paid")
    if row.status != "approved" or row.proposed_by == user.id:
        raise HTTPException(409, "voucher_payment_not_allowed")
    debit = db.get(FinancialAccount, row.debit_account_id)
    credit = db.get(FinancialAccount, row.credit_account_id)
    if debit is None or credit is None:
        raise HTTPException(409, "voucher_account_not_found")
    journal = FinancialJournal(
        idempotency_key=f"voucher:{row.id}",
        reference_type=row.kind,
        reference_id=str(row.id),
        currency=row.currency,
        description=row.description,
        posted_by=user.id,
        lines=[
            FinancialJournalLine(account_id=debit.id, side="debit", amount_minor=row.amount_minor),
            FinancialJournalLine(
                account_id=credit.id, side="credit", amount_minor=row.amount_minor
            ),
        ],
    )
    _check_account_balances(db, [debit, credit], journal.lines)
    db.add(journal)
    _flush(db)
    row.status = "paid"
    row.payment_reference = payment_reference
    row.paid_by = user.id
    row.paid_at = datetime.now(UTC)
    row.journal_id = journal.id
    return _commit(db, row)


def _check_account_balances(db: Session, accounts: list[FinancialAccount], lines) -> None:
    new_totals: dict[uuid.UUID, int] = {}
    by_id = {account.id: account for account in accounts}
    for line in lines:
        sign = 1 if line.side == "debit" else -1
        if by_id[line.account_id].account_type in {"liability", "equity", "revenue"}:
            sign *= -1
        new_totals[line.account_id] = new_totals.get(line.account_id, 0) + sign * line.amount_minor
    for account in accounts:
        if account.account_type not in {"asset", "liability"}:
            continue
        signed_amount = case(
            (FinancialJournalLine.side == "debit", FinancialJournalLine.amount_minor),
            else_=-FinancialJournalLine.amount_minor,
        )
        debit_balance = (
            db.scalar(
                select(func.coalesce(func.sum(signed_amount), 0)).where(
                    FinancialJournalLine.account_id == account.id
                )
            )
            or 0
        )
        normal_balance = debit_balance if account.account_type == "asset" else -debit_balance
        if normal_balance + new_totals.get(account.id, 0) < 0:
            raise HTTPException(409, "financial_account_balance_would_be_negative")


def create_cod_expected(db: Session, user: User, payload: CodExpectedCreate):
    parcel = db.get(Parcel, payload.parcel_id)
    if parcel is None or parcel.merchant_id is None:
        raise HTTPException(404, "merchant_parcel_not_found")
    row = CodTransaction(
        parcel_id=parcel.id,
        merchant_id=parcel.merchant_id,
        expected_amount_minor=payload.expected_amount_minor,
        currency=payload.currency,
        created_by=user.id,
    )
    db.add(row)
    return _commit(db, row)


def _configured_cash_account(db: Session, key: str, currency: str):
    return _configured_account(db, key, currency, "asset")


def _configured_account(db: Session, key: str, currency: str, account_type: str):
    config = db.scalar(
        select(FinanceConfiguration)
        .where(
            FinanceConfiguration.key == key,
            FinanceConfiguration.status == "active",
            or_(
                FinanceConfiguration.effective_from.is_(None),
                FinanceConfiguration.effective_from <= date.today(),
            ),
            or_(
                FinanceConfiguration.effective_to.is_(None),
                FinanceConfiguration.effective_to >= date.today(),
            ),
        )
        .order_by(FinanceConfiguration.version.desc())
    )
    if config is None or currency not in config.value:
        raise HTTPException(409, "finance_configuration_required")
    try:
        account_id = uuid.UUID(str(config.value[currency]))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(409, "finance_configuration_invalid") from None
    account = db.get(FinancialAccount, account_id)
    if (
        account is None
        or not account.is_active
        or account.currency != currency
        or account.account_type != account_type
    ):
        raise HTTPException(409, "finance_configuration_invalid")
    return account


def collect_home_delivery_fee(
    db: Session,
    user: User,
    parcel: Parcel,
    delivery_event_id: uuid.UUID,
    payment_method: str,
) -> HomeDeliveryPayment:
    """Record the recipient's configured LYD fee within delivery completion's transaction."""
    if parcel.home_delivery_payer != "recipient":
        raise HTTPException(409, "recipient_home_delivery_payment_not_required")
    existing = db.scalar(
        select(HomeDeliveryPayment).where(HomeDeliveryPayment.parcel_id == parcel.id)
    )
    if existing is not None:
        if existing.delivery_event_id == delivery_event_id:
            return existing
        raise HTTPException(409, "home_delivery_fee_already_collected")
    config = db.scalar(
        select(FinanceConfiguration)
        .where(
            FinanceConfiguration.key == "home_delivery_fee",
            FinanceConfiguration.status == "active",
            or_(
                FinanceConfiguration.effective_from.is_(None),
                FinanceConfiguration.effective_from <= date.today(),
            ),
            or_(
                FinanceConfiguration.effective_to.is_(None),
                FinanceConfiguration.effective_to >= date.today(),
            ),
        )
        .order_by(FinanceConfiguration.version.desc())
    )
    if config is None:
        raise HTTPException(409, "active_home_delivery_fee_configuration_required")
    try:
        amount_dinars = Decimal(str(config.value["amount_dinars"]))
    except (KeyError, InvalidOperation, TypeError):
        raise HTTPException(409, "invalid_home_delivery_fee_configuration") from None
    if config.value.get("currency") != "LYD" or not amount_dinars.is_finite() or amount_dinars <= 0:
        raise HTTPException(409, "invalid_home_delivery_fee_configuration")
    amount_subunits = amount_dinars * 1000
    if amount_subunits != amount_subunits.to_integral_value() or amount_subunits >= 2**63:
        raise HTTPException(409, "home_delivery_fee_precision_invalid")
    amount_minor = int(amount_subunits)
    cash = _configured_cash_account(db, "home_delivery_cash_accounts", "LYD")
    revenue = _configured_account(db, "home_delivery_revenue_accounts", "LYD", "revenue")
    journal = FinancialJournal(
        idempotency_key=f"home-delivery:{parcel.id}",
        reference_type="home_delivery_fee",
        reference_id=str(parcel.id),
        currency="LYD",
        description=f"Home delivery fee for {parcel.tracking_number}",
        posted_by=user.id,
        lines=[
            FinancialJournalLine(account_id=cash.id, side="debit", amount_minor=amount_minor),
            FinancialJournalLine(account_id=revenue.id, side="credit", amount_minor=amount_minor),
        ],
    )
    _check_account_balances(db, [cash, revenue], journal.lines)
    db.add(journal)
    _flush(db)
    payment = HomeDeliveryPayment(
        parcel_id=parcel.id,
        payer_type="recipient",
        amount_minor=amount_minor,
        currency="LYD",
        payment_method=payment_method,
        idempotency_key=f"home-delivery:{delivery_event_id}",
        delivery_event_id=delivery_event_id,
        collected_by=user.id,
        collected_at=datetime.now(UTC),
        journal_id=journal.id,
    )
    db.add(payment)
    _flush(db)
    return payment


def record_merchant_home_delivery_charge(
    db: Session, user: User, parcel: Parcel, delivery_event_id: uuid.UUID
) -> MerchantHomeDeliveryCharge:
    """Record a merchant-paid fee for the next monthly merchant invoice."""
    if parcel.home_delivery_payer != "merchant" or parcel.merchant_id is None:
        raise HTTPException(409, "merchant_home_delivery_payer_required")
    existing = db.scalar(
        select(MerchantHomeDeliveryCharge).where(MerchantHomeDeliveryCharge.parcel_id == parcel.id)
    )
    if existing is not None:
        if existing.delivery_event_id == delivery_event_id:
            return existing
        raise HTTPException(409, "merchant_home_delivery_fee_already_charged")
    config = db.scalar(
        select(FinanceConfiguration)
        .where(
            FinanceConfiguration.key == "home_delivery_fee",
            FinanceConfiguration.status == "active",
            or_(
                FinanceConfiguration.effective_from.is_(None),
                FinanceConfiguration.effective_from <= date.today(),
            ),
            or_(
                FinanceConfiguration.effective_to.is_(None),
                FinanceConfiguration.effective_to >= date.today(),
            ),
        )
        .order_by(FinanceConfiguration.version.desc())
    )
    if config is None:
        raise HTTPException(409, "active_home_delivery_fee_configuration_required")
    try:
        amount_dinars = Decimal(str(config.value["amount_dinars"]))
    except (KeyError, InvalidOperation, TypeError):
        raise HTTPException(409, "invalid_home_delivery_fee_configuration") from None
    if config.value.get("currency") != "LYD" or not amount_dinars.is_finite() or amount_dinars <= 0:
        raise HTTPException(409, "invalid_home_delivery_fee_configuration")
    amount_subunits = amount_dinars * 1000
    if amount_subunits != amount_subunits.to_integral_value() or amount_subunits >= 2**63:
        raise HTTPException(409, "home_delivery_fee_precision_invalid")
    charge = MerchantHomeDeliveryCharge(
        parcel_id=parcel.id,
        merchant_id=parcel.merchant_id,
        amount_minor=int(amount_subunits),
        currency="LYD",
        delivery_event_id=delivery_event_id,
        created_by=user.id,
        created_at=datetime.now(UTC),
    )
    db.add(charge)
    _flush(db)
    return charge


def collect_cod(db: Session, user: User, cod_id: uuid.UUID, payload: CodCollect):
    existing_journal = db.scalar(
        select(FinancialJournal).where(FinancialJournal.idempotency_key == payload.idempotency_key)
    )
    cod = db.scalar(select(CodTransaction).where(CodTransaction.id == cod_id).with_for_update())
    if cod is None:
        raise HTTPException(404, "cod_transaction_not_found")
    if existing_journal and cod.journal_id == existing_journal.id:
        return cod
    if cod.status != "expected":
        raise HTTPException(409, "cod_already_collected")
    permissions = {p.key for role in user.roles for p in role.permissions}
    if not {"cod.collect", "delivery.operate"}.issubset(permissions):
        raise HTTPException(403, "permission_denied")
    assigned_run = db.scalar(
        select(DeliveryRun)
        .join(DeliveryRunParcel, DeliveryRunParcel.run_id == DeliveryRun.id)
        .where(
            DeliveryRunParcel.parcel_id == cod.parcel_id,
            DeliveryRun.driver_id == user.id,
            DeliveryRun.status == "dispatched",
        )
    )
    if assigned_run is None:
        raise HTTPException(404, "assigned_dispatched_delivery_run_required")
    cash = _configured_cash_account(db, "cod_cash_accounts", cod.currency)
    liability = db.scalar(
        select(FinancialAccount).where(
            FinancialAccount.code == "MERCHANT_COD_PAYABLE",
            FinancialAccount.merchant_id == cod.merchant_id,
            FinancialAccount.currency == cod.currency,
            FinancialAccount.is_active.is_(True),
        )
    )
    if liability is None or liability.account_type != "liability":
        raise HTTPException(409, "merchant_cod_liability_account_required")
    journal = FinancialJournal(
        idempotency_key=payload.idempotency_key,
        reference_type="cod_collection",
        reference_id=str(cod.id),
        currency=cod.currency,
        description=f"COD collection for parcel {cod.parcel_id}",
        posted_by=user.id,
        lines=[
            FinancialJournalLine(
                account_id=cash.id, side="debit", amount_minor=payload.actual_amount_minor
            ),
            FinancialJournalLine(
                account_id=liability.id, side="credit", amount_minor=payload.actual_amount_minor
            ),
        ]
        if payload.actual_amount_minor
        else [],
    )
    if payload.actual_amount_minor == 0:
        raise HTTPException(422, "cod_amount_must_be_positive")
    db.add(journal)
    _flush(db)
    cod.collected_amount_minor = payload.actual_amount_minor
    cod.collection_method = payload.collection_method
    cod.collected_by = user.id
    cod.collected_at = datetime.now(UTC)
    cod.journal_id = journal.id
    cod.status = (
        "collected" if payload.actual_amount_minor == cod.expected_amount_minor else "variance"
    )
    _commit(db, cod)
    return cod


def create_handover(db: Session, user: User, payload: CashHandoverCreate):
    if len(set(payload.cod_transaction_ids)) != len(payload.cod_transaction_ids):
        raise HTTPException(422, "duplicate_cod_transaction")
    transactions = list(
        db.scalars(select(CodTransaction).where(CodTransaction.id.in_(payload.cod_transaction_ids)))
    )
    if len(transactions) != len(payload.cod_transaction_ids):
        raise HTTPException(404, "cod_transaction_not_found")
    currencies = {row.currency for row in transactions}
    if len(currencies) != 1 or any(
        row.status not in {"collected", "variance"} for row in transactions
    ):
        raise HTTPException(409, "cod_transactions_not_handover_ready")
    total = sum(row.collected_amount_minor or 0 for row in transactions)
    code = f"CH-{uuid.uuid4().hex[:12].upper()}"
    row = CashHandover(
        code=code,
        currency=transactions[0].currency,
        total_amount_minor=total,
        submitted_by=user.id,
        items=[
            CashHandoverItem(cod_transaction_id=t.id, amount_minor=t.collected_amount_minor or 0)
            for t in transactions
        ],
    )
    db.add(row)
    return _commit(db, row)


def accept_handover(db: Session, user: User, handover_id: uuid.UUID, received_amount_minor: int):
    row = db.scalar(
        select(CashHandover)
        .options(selectinload(CashHandover.items))
        .where(CashHandover.id == handover_id)
    )
    if row is None:
        raise HTTPException(404, "cash_handover_not_found")
    if row.status != "submitted" or row.submitted_by == user.id:
        raise HTTPException(409, "handover_approval_not_allowed")
    row.received_amount_minor = received_amount_minor
    row.status = "accepted" if received_amount_minor == row.total_amount_minor else "variance"
    row.accepted_by = user.id
    row.accepted_at = datetime.now(UTC)
    _flush(db)
    for item in row.items:
        cod = db.get(CodTransaction, item.cod_transaction_id)
        if cod and cod.status == "collected" and row.status == "accepted":
            cod.status = "reconciled"
    return _commit(db, row)


def create_settlement(db: Session, user: User, payload: SettlementCreate):
    if len(set(payload.cod_transaction_ids)) != len(payload.cod_transaction_ids):
        raise HTTPException(422, "duplicate_cod_transaction")
    transactions = list(
        db.scalars(select(CodTransaction).where(CodTransaction.id.in_(payload.cod_transaction_ids)))
    )
    if len(transactions) != len(payload.cod_transaction_ids):
        raise HTTPException(404, "cod_transaction_not_found")
    if any(t.merchant_id != payload.merchant_id or t.status != "reconciled" for t in transactions):
        raise HTTPException(409, "only_reconciled_merchant_cod_can_be_settled")
    currencies = {t.currency for t in transactions}
    if len(currencies) != 1:
        raise HTTPException(422, "settlement_currency_mismatch")
    total = sum(t.collected_amount_minor or 0 for t in transactions)
    if total <= 0:
        raise HTTPException(422, "settlement_amount_must_be_positive")
    row = MerchantSettlement(
        code=f"MS-{uuid.uuid4().hex[:12].upper()}",
        merchant_id=payload.merchant_id,
        currency=transactions[0].currency,
        amount_minor=total,
        created_by=user.id,
        items=[
            SettlementItem(cod_transaction_id=t.id, amount_minor=t.collected_amount_minor or 0)
            for t in transactions
        ],
    )
    db.add(row)
    return _commit(db, row)


def approve_settlement(db: Session, user: User, settlement_id: uuid.UUID):
    row = db.get(MerchantSettlement, settlement_id)
    if row is None:
        raise HTTPException(404, "settlement_not_found")
    if row.status != "draft" or row.created_by == user.id:
        raise HTTPException(409, "settlement_approval_not_allowed")
    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.now(UTC)
    return _commit(db, row)


def pay_settlement(db: Session, user: User, settlement_id: uuid.UUID, reference: str):
    row = db.scalar(
        select(MerchantSettlement)
        .options(selectinload(MerchantSettlement.items))
        .where(MerchantSettlement.id == settlement_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "settlement_not_found")
    if row.status != "approved":
        raise HTTPException(409, "settlement_payment_not_allowed")
    cash = _configured_cash_account(db, "settlement_cash_accounts", row.currency)
    liability = db.scalar(
        select(FinancialAccount).where(
            FinancialAccount.code == "MERCHANT_COD_PAYABLE",
            FinancialAccount.merchant_id == row.merchant_id,
            FinancialAccount.currency == row.currency,
            FinancialAccount.is_active.is_(True),
        )
    )
    if liability is None or liability.account_type != "liability":
        raise HTTPException(409, "merchant_cod_liability_account_required")
    journal = FinancialJournal(
        idempotency_key=f"settlement:{row.id}",
        reference_type="merchant_settlement",
        reference_id=str(row.id),
        currency=row.currency,
        description=f"Merchant settlement {row.code}",
        posted_by=user.id,
        lines=[
            FinancialJournalLine(
                account_id=liability.id, side="debit", amount_minor=row.amount_minor
            ),
            FinancialJournalLine(account_id=cash.id, side="credit", amount_minor=row.amount_minor),
        ],
    )
    _check_account_balances(db, [liability, cash], journal.lines)
    db.add(journal)
    _flush(db)
    row.status = "paid"
    row.payment_reference = reference
    row.paid_by = user.id
    row.paid_at = datetime.now(UTC)
    row.journal_id = journal.id
    for item in row.items:
        cod = db.get(CodTransaction, item.cod_transaction_id)
        if cod:
            cod.status = "settled"
    return _commit(db, row)


def create_plan(db: Session, user: User, payload: SubscriptionPlanCreate):
    latest = db.scalar(
        select(SubscriptionPlan)
        .where(SubscriptionPlan.code == payload.code)
        .order_by(SubscriptionPlan.version.desc())
    )
    row = SubscriptionPlan(
        **payload.model_dump(),
        version=(latest.version + 1) if latest else 1,
        created_by=user.id,
    )
    db.add(row)
    return _commit(db, row)


def activate_plan(db: Session, user: User, plan_id: uuid.UUID, expected_version: int):
    row = db.scalar(
        select(SubscriptionPlan).where(SubscriptionPlan.id == plan_id).with_for_update()
    )
    if row is None:
        raise HTTPException(404, "subscription_plan_not_found")
    if row.status != "draft" or row.created_by == user.id:
        raise HTTPException(409, "plan_approval_not_allowed")
    if row.version != expected_version:
        raise HTTPException(409, "stale_subscription_plan")
    if row.currency is None or row.monthly_fee_minor is None or row.parcel_allowance is None:
        raise HTTPException(409, "plan_configuration_incomplete")
    if row.parcel_allowance <= 0:
        raise HTTPException(422, "finite_positive_parcel_allowance_required")
    if row.effective_from is None:
        raise HTTPException(422, "plan_effective_from_required")
    if row.effective_to and row.effective_to < row.effective_from:
        raise HTTPException(422, "invalid_effective_window")
    row.status = "active"
    row.approved_by = user.id
    return _commit(db, row)


def create_subscription(
    db: Session,
    user: User,
    merchant_id: uuid.UUID,
    plan_id: uuid.UUID,
    starts_on: date,
    ends_on: date,
):
    merchant = db.get(Merchant, merchant_id)
    plan = db.get(SubscriptionPlan, plan_id)
    if merchant is None or plan is None:
        raise HTTPException(404, "merchant_or_plan_not_found")
    if plan.status != "active" or starts_on > ends_on:
        raise HTTPException(409, "active_plan_and_valid_subscription_dates_required")
    if plan.effective_from and starts_on < plan.effective_from:
        raise HTTPException(422, "subscription_before_plan_effective_date")
    if plan.effective_to and ends_on > plan.effective_to:
        raise HTTPException(422, "subscription_after_plan_expiry")
    row = MerchantSubscription(
        merchant_id=merchant_id,
        plan_id=plan_id,
        starts_on=starts_on,
        ends_on=ends_on,
        created_by=user.id,
    )
    db.add(row)
    return _commit(db, row)


def issue_subscription_invoice(
    db: Session, user: User, subscription_id: uuid.UUID, period_start: date, period_end: date
):
    subscription = db.get(MerchantSubscription, subscription_id)
    if subscription is None:
        raise HTTPException(404, "subscription_not_found")
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None or plan.monthly_fee_minor is None or plan.currency is None:
        raise HTTPException(409, "active_priced_plan_required")
    if period_start.day != 1 or period_end.day != monthrange(period_end.year, period_end.month)[1]:
        raise HTTPException(422, "invoice_period_must_cover_calendar_month")
    if (
        period_start > period_end
        or period_start < subscription.starts_on
        or period_end > subscription.ends_on
    ):
        raise HTTPException(422, "invoice_period_outside_subscription")
    period_start_at = datetime.combine(period_start, datetime.min.time(), UTC)
    period_end_exclusive = datetime.combine(period_end, datetime.min.time(), UTC).replace(
        day=period_end.day
    )
    period_end_exclusive = period_end_exclusive.replace(hour=0, minute=0, second=0, microsecond=0)
    if period_end.month == 12:
        period_end_exclusive = datetime(period_end.year + 1, 1, 1, tzinfo=UTC)
    else:
        period_end_exclusive = datetime(period_end.year, period_end.month + 1, 1, tzinfo=UTC)
    unbilled_home_delivery_charges = list(
        db.scalars(
            select(MerchantHomeDeliveryCharge)
            .where(
                MerchantHomeDeliveryCharge.merchant_id == subscription.merchant_id,
                MerchantHomeDeliveryCharge.currency == "LYD",
                MerchantHomeDeliveryCharge.invoice_id.is_(None),
                MerchantHomeDeliveryCharge.created_at >= period_start_at,
                MerchantHomeDeliveryCharge.created_at < period_end_exclusive,
            )
            .with_for_update()
        )
    )
    home_delivery_fees_minor = sum(charge.amount_minor for charge in unbilled_home_delivery_charges)
    if home_delivery_fees_minor and plan.currency != "LYD":
        raise HTTPException(409, "merchant_home_delivery_invoice_currency_mismatch")
    invoice_currency = "LYD" if home_delivery_fees_minor else plan.currency
    invoice_total = plan.monthly_fee_minor + home_delivery_fees_minor
    row = SubscriptionInvoice(
        id=uuid.uuid4(),
        code=f"INV-{uuid.uuid4().hex[:12].upper()}",
        subscription_id=subscription.id,
        period_start=period_start,
        period_end=period_end,
        amount_minor=invoice_total,
        subscription_fee_minor=plan.monthly_fee_minor,
        home_delivery_fees_minor=home_delivery_fees_minor,
        currency=invoice_currency,
        status="paid" if invoice_total == 0 else "issued",
        issued_by=user.id,
        paid_by=user.id if invoice_total == 0 else None,
        paid_at=datetime.now(UTC) if invoice_total == 0 else None,
        payment_reference="configured_zero_fee" if invoice_total == 0 else None,
    )
    if invoice_total:
        receivable = db.scalar(
            select(FinancialAccount).where(
                FinancialAccount.code == "MERCHANT_SUBSCRIPTION_RECEIVABLE",
                FinancialAccount.merchant_id == subscription.merchant_id,
                FinancialAccount.currency == invoice_currency,
                FinancialAccount.is_active.is_(True),
            )
        )
        if receivable is None or receivable.account_type != "asset":
            raise HTTPException(409, "merchant_subscription_receivable_account_required")
        journal_lines = []
        accounts = [receivable]
        if plan.monthly_fee_minor:
            subscription_revenue = _configured_account(
                db, "subscription_revenue_accounts", plan.currency, "revenue"
            )
            accounts.append(subscription_revenue)
            journal_lines.extend(
                [
                    FinancialJournalLine(
                        account_id=receivable.id,
                        side="debit",
                        amount_minor=plan.monthly_fee_minor,
                    ),
                    FinancialJournalLine(
                        account_id=subscription_revenue.id,
                        side="credit",
                        amount_minor=plan.monthly_fee_minor,
                    ),
                ]
            )
        if home_delivery_fees_minor:
            delivery_revenue = _configured_account(
                db, "home_delivery_revenue_accounts", "LYD", "revenue"
            )
            accounts.append(delivery_revenue)
            journal_lines.extend(
                [
                    FinancialJournalLine(
                        account_id=receivable.id,
                        side="debit",
                        amount_minor=home_delivery_fees_minor,
                    ),
                    FinancialJournalLine(
                        account_id=delivery_revenue.id,
                        side="credit",
                        amount_minor=home_delivery_fees_minor,
                    ),
                ]
            )
        invoice_journal = FinancialJournal(
            idempotency_key=f"invoice-issue:{row.id}",
            reference_type="subscription_invoice",
            reference_id=str(row.id),
            currency=invoice_currency,
            description=f"Invoice {row.code}",
            posted_by=user.id,
            lines=journal_lines,
        )
        _check_account_balances(db, accounts, invoice_journal.lines)
        db.add(invoice_journal)
        db.flush()
        row.issued_journal_id = invoice_journal.id
    db.add(row)
    # Merchant delivery charges reference the invoice row, so persist its UUID
    # before assigning the foreign key (required by PostgreSQL).
    db.flush()
    for charge in unbilled_home_delivery_charges:
        charge.invoice_id = row.id
    if invoice_total == 0:
        subscription.status = "active"
    return _commit(db, row)


def pay_subscription_invoice(
    db: Session, user: User, invoice_id: uuid.UUID, reference: str, method: str
):
    invoice = db.scalar(
        select(SubscriptionInvoice).where(SubscriptionInvoice.id == invoice_id).with_for_update()
    )
    if invoice is None:
        raise HTTPException(404, "subscription_invoice_not_found")
    if invoice.status != "issued":
        raise HTTPException(409, "invoice_not_payable")
    subscription = db.get(MerchantSubscription, invoice.subscription_id)
    if subscription is None:
        raise HTTPException(409, "subscription_not_found")
    cash = _configured_cash_account(db, "subscription_cash_accounts", invoice.currency)
    receivable = db.scalar(
        select(FinancialAccount).where(
            FinancialAccount.code == "MERCHANT_SUBSCRIPTION_RECEIVABLE",
            FinancialAccount.merchant_id == subscription.merchant_id,
            FinancialAccount.currency == invoice.currency,
            FinancialAccount.is_active.is_(True),
        )
    )
    if receivable is None or receivable.account_type != "asset":
        raise HTTPException(409, "merchant_subscription_receivable_account_required")
    journal = FinancialJournal(
        idempotency_key=f"invoice-payment:{invoice.id}",
        reference_type="subscription_invoice_payment",
        reference_id=str(invoice.id),
        currency=invoice.currency,
        description=f"Payment {invoice.code}",
        posted_by=user.id,
        lines=[
            FinancialJournalLine(
                account_id=cash.id, side="debit", amount_minor=invoice.amount_minor
            ),
            FinancialJournalLine(
                account_id=receivable.id, side="credit", amount_minor=invoice.amount_minor
            ),
        ],
    )
    _check_account_balances(db, [cash, receivable], journal.lines)
    db.add(journal)
    _flush(db)
    invoice.status = "paid"
    invoice.payment_reference = reference
    invoice.payment_method = method
    invoice.paid_by = user.id
    invoice.paid_at = datetime.now(UTC)
    invoice.journal_id = journal.id
    subscription.status = "active"
    return _commit(db, invoice)


def record_subscription_usage(
    db: Session, user: User, subscription_id: uuid.UUID, parcel_id: uuid.UUID
):
    subscription = db.get(MerchantSubscription, subscription_id)
    parcel = db.get(Parcel, parcel_id)
    today = date.today()
    if subscription is None or parcel is None:
        raise HTTPException(404, "subscription_or_parcel_not_found")
    if (
        subscription.status != "active"
        or not subscription.starts_on <= today <= subscription.ends_on
    ):
        raise HTTPException(409, "subscription_not_active")
    if parcel.merchant_id != subscription.merchant_id:
        raise HTTPException(404, "merchant_parcel_not_found")
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None or plan.parcel_allowance is None:
        raise HTTPException(409, "subscription_allowance_unconfigured")
    month_start = date(today.year, today.month, 1)
    next_month = date(today.year + (today.month == 12), (today.month % 12) + 1, 1)
    used = (
        db.scalar(
            select(func.count(SubscriptionUsage.id)).where(
                SubscriptionUsage.subscription_id == subscription.id,
                SubscriptionUsage.recorded_at
                >= datetime.combine(month_start, datetime.min.time(), UTC),
                SubscriptionUsage.recorded_at
                < datetime.combine(next_month, datetime.min.time(), UTC),
            )
        )
        or 0
    )
    if used >= plan.parcel_allowance:
        raise HTTPException(409, "subscription_allowance_exhausted")
    row = SubscriptionUsage(
        subscription_id=subscription.id, parcel_id=parcel.id, recorded_by=user.id
    )
    db.add(row)
    return _commit(db, row)


def reserve_subscription_parcel(db: Session, user: User, parcel: Parcel) -> None:
    """Reserve one plan unit inside parcel registration's database transaction."""
    if parcel.merchant_id is None:
        return
    today = datetime.now(UTC).date()
    subscriptions = list(
        db.scalars(
            select(MerchantSubscription)
            .where(
                MerchantSubscription.merchant_id == parcel.merchant_id,
                MerchantSubscription.status == "active",
                MerchantSubscription.starts_on <= today,
                MerchantSubscription.ends_on >= today,
            )
            .with_for_update()
        )
    )
    if len(subscriptions) != 1:
        raise HTTPException(409, "exactly_one_active_subscription_required")
    subscription = subscriptions[0]
    plan = db.get(SubscriptionPlan, subscription.plan_id)
    if plan is None or plan.parcel_allowance is None:
        raise HTTPException(409, "subscription_allowance_unconfigured")
    month_start = date(today.year, today.month, 1)
    next_month = date(today.year + (today.month == 12), (today.month % 12) + 1, 1)
    used = (
        db.scalar(
            select(func.count(SubscriptionUsage.id)).where(
                SubscriptionUsage.subscription_id == subscription.id,
                SubscriptionUsage.recorded_at
                >= datetime.combine(month_start, datetime.min.time(), UTC),
                SubscriptionUsage.recorded_at
                < datetime.combine(next_month, datetime.min.time(), UTC),
            )
        )
        or 0
    )
    if used >= plan.parcel_allowance:
        raise HTTPException(409, "subscription_allowance_exhausted")
    db.add(
        SubscriptionUsage(
            subscription_id=subscription.id,
            parcel_id=parcel.id,
            recorded_by=user.id,
        )
    )
