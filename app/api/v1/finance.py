from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.csv_export import csv_response
from app.core.permissions import require_permission
from app.db.session import get_db
from app.models.finance import (
    CashHandover,
    CodTransaction,
    FinanceConfiguration,
    FinancialAccount,
    FinancialJournal,
    FinancialJournalLine,
    FinancialVoucher,
    HomeDeliveryPayment,
    MerchantSettlement,
    MerchantSubscription,
    SubscriptionInvoice,
    SubscriptionPlan,
)
from app.models.identity import User
from app.schemas.finance import (
    CashHandoverAction,
    CashHandoverCreate,
    CashHandoverRead,
    CodCollect,
    CodExpectedCreate,
    CodTransactionRead,
    FinanceConfigurationAction,
    FinanceConfigurationCreate,
    FinanceConfigurationRead,
    FinancialAccountCreate,
    FinancialAccountRead,
    FinancialJournalRead,
    FinancialVoucherApprove,
    FinancialVoucherCreate,
    FinancialVoucherPay,
    FinancialVoucherRead,
    GeneralLedgerEntryRead,
    GeneralLedgerRead,
    HomeDeliveryPaymentRead,
    JournalCreate,
    JournalReversalApprove,
    JournalReversalCreate,
    JournalReversalPost,
    JournalReversalRead,
    MerchantSubscriptionCreate,
    MerchantSubscriptionRead,
    SettlementApprove,
    SettlementCreate,
    SettlementPay,
    SettlementRead,
    SubscriptionInvoiceCreate,
    SubscriptionInvoicePay,
    SubscriptionInvoiceRead,
    SubscriptionPlanCreate,
    SubscriptionPlanRead,
    TrialBalanceLine,
    TrialBalanceRead,
)
from app.services import finance as service

router = APIRouter(prefix="/finance", tags=["finance", "COD", "settlements"])


@router.get("/reports/trial-balance", response_model=TrialBalanceRead)
def trial_balance(
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.read")),
):
    if period_start and period_end and period_start > period_end:
        raise HTTPException(422, "invalid_report_period")
    debit_total = func.coalesce(
        func.sum(
            case(
                (FinancialJournalLine.side == "debit", FinancialJournalLine.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    credit_total = func.coalesce(
        func.sum(
            case(
                (FinancialJournalLine.side == "credit", FinancialJournalLine.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    query = (
        select(
            FinancialAccount.id,
            FinancialAccount.code,
            FinancialAccount.name,
            FinancialAccount.account_type,
            FinancialAccount.currency,
            debit_total.label("debits_minor"),
            credit_total.label("credits_minor"),
        )
        .join(FinancialJournalLine, FinancialJournalLine.account_id == FinancialAccount.id)
        .join(FinancialJournal, FinancialJournal.id == FinancialJournalLine.journal_id)
    )
    if period_start:
        query = query.where(
            FinancialJournal.posted_at >= datetime.combine(period_start, datetime.min.time(), UTC)
        )
    if period_end:
        query = query.where(
            FinancialJournal.posted_at
            < datetime.combine(period_end + timedelta(days=1), datetime.min.time(), UTC)
        )
    query = query.group_by(
        FinancialAccount.id,
        FinancialAccount.code,
        FinancialAccount.name,
        FinancialAccount.account_type,
        FinancialAccount.currency,
    ).order_by(FinancialAccount.currency, FinancialAccount.code)
    lines = []
    totals: dict[str, dict[str, int]] = {}
    for row in db.execute(query):
        debit = int(row.debits_minor)
        credit = int(row.credits_minor)
        lines.append(
            TrialBalanceLine(
                account_id=row.id,
                account_code=row.code,
                account_name=row.name,
                account_type=row.account_type,
                currency=row.currency,
                debits_minor=debit,
                credits_minor=credit,
                net_debit_minor=debit - credit,
            )
        )
        totals.setdefault(row.currency, {"debits_minor": 0, "credits_minor": 0})
        totals[row.currency]["debits_minor"] += debit
        totals[row.currency]["credits_minor"] += credit
    return TrialBalanceRead(
        period_start=period_start,
        period_end=period_end,
        lines=lines,
        totals_by_currency=totals,
    )


@router.get(
    "/reports/trial-balance/export.csv",
    response_class=Response,
    summary="Export trial balance as CSV",
)
def export_trial_balance_csv(
    period_start: date | None = None,
    period_end: date | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.read")),
):
    report = trial_balance(period_start, period_end, db, user)
    return csv_response(
        "al-ramsha-trial-balance.csv",
        [
            "account_id",
            "account_code",
            "account_name",
            "account_type",
            "currency",
            "debits_minor",
            "credits_minor",
            "net_debit_minor",
        ],
        (
            [
                line.account_id,
                line.account_code,
                line.account_name,
                line.account_type,
                line.currency,
                line.debits_minor,
                line.credits_minor,
                line.net_debit_minor,
            ]
            for line in report.lines
        ),
    )


@router.get("/reports/general-ledger", response_model=GeneralLedgerRead)
def general_ledger(
    account_id: UUID,
    period_start: date | None = None,
    period_end: date | None = None,
    offset: int = Query(default=0, ge=0, le=50000),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.read")),
):
    if period_start and period_end and period_start > period_end:
        raise HTTPException(422, "invalid_report_period")
    account = db.get(FinancialAccount, account_id)
    if account is None:
        raise HTTPException(404, "financial_account_not_found")

    filters = [FinancialJournalLine.account_id == account_id]
    if period_start:
        start_at = datetime.combine(period_start, datetime.min.time(), UTC)
        filters.append(FinancialJournal.posted_at >= start_at)
    if period_end:
        end_before = datetime.combine(period_end + timedelta(days=1), datetime.min.time(), UTC)
        filters.append(FinancialJournal.posted_at < end_before)

    opening_net = 0
    if period_start:
        opening_signed = case(
            (FinancialJournalLine.side == "debit", FinancialJournalLine.amount_minor),
            else_=-FinancialJournalLine.amount_minor,
        )
        opening_net = int(
            db.scalar(
                select(func.coalesce(func.sum(opening_signed), 0))
                .select_from(FinancialJournalLine)
                .join(FinancialJournal, FinancialJournal.id == FinancialJournalLine.journal_id)
                .where(
                    FinancialJournalLine.account_id == account_id,
                    FinancialJournal.posted_at < start_at,
                )
            )
            or 0
        )

    debit_total = func.coalesce(
        func.sum(
            case(
                (FinancialJournalLine.side == "debit", FinancialJournalLine.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    credit_total = func.coalesce(
        func.sum(
            case(
                (FinancialJournalLine.side == "credit", FinancialJournalLine.amount_minor),
                else_=0,
            )
        ),
        0,
    )
    totals = db.execute(
        select(debit_total.label("debits"), credit_total.label("credits"))
        .select_from(FinancialJournalLine)
        .join(FinancialJournal, FinancialJournal.id == FinancialJournalLine.journal_id)
        .where(*filters)
    ).one()
    period_debits = int(totals.debits)
    period_credits = int(totals.credits)
    total = int(
        db.scalar(
            select(func.count())
            .select_from(FinancialJournalLine)
            .join(FinancialJournal, FinancialJournal.id == FinancialJournalLine.journal_id)
            .where(*filters)
        )
        or 0
    )

    signed_minor = case(
        (FinancialJournalLine.side == "debit", FinancialJournalLine.amount_minor),
        else_=-FinancialJournalLine.amount_minor,
    )
    running_minor = func.sum(signed_minor).over(
        order_by=(FinancialJournal.posted_at, FinancialJournal.id, FinancialJournalLine.id)
    )
    entry_query = (
        select(
            FinancialJournal.id.label("journal_id"),
            FinancialJournalLine.id.label("journal_line_id"),
            FinancialJournal.posted_at,
            FinancialJournal.reference_type,
            FinancialJournal.reference_id,
            FinancialJournal.description,
            FinancialJournal.currency,
            FinancialJournalLine.side,
            FinancialJournalLine.amount_minor,
            running_minor.label("period_running_net"),
        )
        .join(FinancialJournalLine, FinancialJournalLine.journal_id == FinancialJournal.id)
        .where(*filters)
        .subquery()
    )
    page = db.execute(
        select(entry_query)
        .order_by(entry_query.c.posted_at, entry_query.c.journal_id, entry_query.c.journal_line_id)
        .offset(offset)
        .limit(limit)
    )
    entries = [
        GeneralLedgerEntryRead(
            **{
                **dict(row._mapping),
                "running_net_debit_minor": opening_net + int(row.period_running_net),
            }
        )
        for row in page
    ]
    return GeneralLedgerRead(
        account_id=account.id,
        account_code=account.code,
        account_name=account.name,
        account_type=account.account_type,
        currency=account.currency,
        period_start=period_start,
        period_end=period_end,
        opening_net_debit_minor=opening_net,
        period_debits_minor=period_debits,
        period_credits_minor=period_credits,
        closing_net_debit_minor=opening_net + period_debits - period_credits,
        offset=offset,
        limit=limit,
        total=total,
        entries=entries,
    )


@router.get(
    "/reports/general-ledger/export.csv",
    response_class=Response,
    summary="Export the selected general-ledger page as CSV",
)
def export_general_ledger_csv(
    account_id: UUID,
    period_start: date | None = None,
    period_end: date | None = None,
    offset: int = Query(default=0, ge=0, le=50000),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.read")),
):
    # Share the same report calculation so CSV running balances match the API report exactly.
    report = general_ledger(account_id, period_start, period_end, offset, limit, db, user)
    return csv_response(
        f"al-ramsha-ledger-{report.account_code}-page-{offset + 1}.csv",
        [
            "posted_at",
            "journal_id",
            "journal_line_id",
            "reference_type",
            "reference_id",
            "description",
            "currency",
            "side",
            "amount_minor",
            "running_net_debit_minor",
        ],
        (
            [
                entry.posted_at.isoformat(),
                entry.journal_id,
                entry.journal_line_id,
                entry.reference_type,
                entry.reference_id,
                entry.description,
                entry.currency,
                entry.side,
                entry.amount_minor,
                entry.running_net_debit_minor,
            ]
            for entry in report.entries
        ),
    )


@router.get("/home-delivery-payments", response_model=list[HomeDeliveryPaymentRead])
def list_home_delivery_payments(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    rows = db.scalars(
        select(HomeDeliveryPayment).order_by(HomeDeliveryPayment.collected_at.desc()).limit(200)
    )
    return [
        {
            "id": row.id,
            "parcel_id": row.parcel_id,
            "payer_type": row.payer_type,
            "amount_dinars": f"{Decimal(row.amount_minor) / 1000:.3f}",
            "currency": row.currency,
            "payment_method": row.payment_method,
            "delivery_event_id": row.delivery_event_id,
            "collected_by": row.collected_by,
            "collected_at": row.collected_at,
            "journal_id": row.journal_id,
        }
        for row in rows
    ]


@router.get("/configurations", response_model=list[FinanceConfigurationRead])
def list_configurations(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(FinanceConfiguration).order_by(
                FinanceConfiguration.key, FinanceConfiguration.version
            )
        )
    )


@router.post(
    "/configurations", response_model=FinanceConfigurationRead, status_code=status.HTTP_201_CREATED
)
def create_configuration(
    payload: FinanceConfigurationCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.configure")),
):
    return service.create_configuration(db, user, payload)


@router.post("/configurations/{config_id}/activate", response_model=FinanceConfigurationRead)
def activate_configuration(
    config_id: UUID,
    payload: FinanceConfigurationAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.activate_configuration(db, user, config_id, payload.expected_version)


@router.get("/accounts", response_model=list[FinancialAccountRead])
def list_accounts(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(FinancialAccount).order_by(FinancialAccount.currency, FinancialAccount.code)
        )
    )


@router.post("/accounts", response_model=FinancialAccountRead, status_code=status.HTTP_201_CREATED)
def create_account(
    payload: FinancialAccountCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.configure")),
):
    return service.create_account(db, payload)


@router.get("/journals", response_model=list[FinancialJournalRead])
def list_journals(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(select(FinancialJournal).order_by(FinancialJournal.posted_at.desc()).limit(200))
    )


@router.post("/journals", response_model=FinancialJournalRead, status_code=status.HTTP_201_CREATED)
def post_journal(
    payload: JournalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.post_journal(db, user, payload)


@router.get("/reversals", response_model=list[JournalReversalRead])
def list_reversals(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return service.list_reversals(db)


@router.post(
    "/journals/{journal_id}/reversals",
    response_model=JournalReversalRead,
    status_code=status.HTTP_201_CREATED,
)
def request_journal_reversal(
    journal_id: UUID,
    payload: JournalReversalCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.reverse")),
):
    return service.request_journal_reversal(db, user, journal_id, payload.reason)


@router.post("/reversals/{reversal_id}/approve", response_model=JournalReversalRead)
def approve_journal_reversal(
    reversal_id: UUID,
    _payload: JournalReversalApprove,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.reverse")),
):
    return service.approve_journal_reversal(db, user, reversal_id)


@router.post("/reversals/{reversal_id}/post", response_model=JournalReversalRead)
def post_journal_reversal(
    reversal_id: UUID,
    payload: JournalReversalPost,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.post_journal_reversal(db, user, reversal_id, payload.payment_reference)


@router.get("/vouchers", response_model=list[FinancialVoucherRead])
def list_vouchers(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(select(FinancialVoucher).order_by(FinancialVoucher.created_at.desc()).limit(200))
    )


@router.post("/vouchers", response_model=FinancialVoucherRead, status_code=status.HTTP_201_CREATED)
def create_voucher(
    payload: FinancialVoucherCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.create_voucher(db, user, payload)


@router.post("/vouchers/{voucher_id}/approve", response_model=FinancialVoucherRead)
def approve_voucher(
    voucher_id: UUID,
    payload: FinancialVoucherApprove,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.approve_voucher(db, user, voucher_id)


@router.post("/vouchers/{voucher_id}/pay", response_model=FinancialVoucherRead)
def pay_voucher(
    voucher_id: UUID,
    payload: FinancialVoucherPay,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.pay_voucher(db, user, voucher_id, payload.payment_reference)


@router.post("/cod", response_model=CodTransactionRead, status_code=status.HTTP_201_CREATED)
def record_cod_expected(
    payload: CodExpectedCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.create_cod_expected(db, user, payload)


@router.get("/cod", response_model=list[CodTransactionRead])
def list_cod(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(select(CodTransaction).order_by(CodTransaction.created_at.desc()).limit(200))
    )


@router.get("/cod/{cod_id}", response_model=CodTransactionRead)
def read_cod(
    cod_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.read")),
):
    row = db.get(CodTransaction, cod_id)
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(404, "cod_transaction_not_found")
    return row


@router.post("/cod/{cod_id}/collect", response_model=CodTransactionRead)
def collect_cod(
    cod_id: UUID,
    payload: CodCollect,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("cod.collect")),
):
    return service.collect_cod(db, user, cod_id, payload)


@router.post(
    "/cash-handovers", response_model=CashHandoverRead, status_code=status.HTTP_201_CREATED
)
def create_handover(
    payload: CashHandoverCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.create_handover(db, user, payload)


@router.get("/cash-handovers", response_model=list[CashHandoverRead])
def list_handovers(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(select(CashHandover).order_by(CashHandover.created_at.desc()).limit(200))
    )


@router.get("/cash-handovers/{handover_id}", response_model=CashHandoverRead)
def read_handover(
    handover_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.read")),
):
    row = db.get(CashHandover, handover_id)
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(404, "cash_handover_not_found")
    return row


@router.post("/cash-handovers/{handover_id}/accept", response_model=CashHandoverRead)
def accept_handover(
    handover_id: UUID,
    payload: CashHandoverAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.accept_handover(db, user, handover_id, payload.received_amount_minor)


@router.post("/settlements", response_model=SettlementRead, status_code=status.HTTP_201_CREATED)
def create_settlement(
    payload: SettlementCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.create_settlement(db, user, payload)


@router.get("/settlements", response_model=list[SettlementRead])
def list_settlements(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(MerchantSettlement).order_by(MerchantSettlement.created_at.desc()).limit(200)
        )
    )


@router.get("/settlements/{settlement_id}", response_model=SettlementRead)
def read_settlement(
    settlement_id: UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("finance.read")),
):
    row = db.get(MerchantSettlement, settlement_id)
    if row is None:
        from fastapi import HTTPException

        raise HTTPException(404, "settlement_not_found")
    return row


@router.post("/settlements/{settlement_id}/approve", response_model=SettlementRead)
def approve_settlement(
    settlement_id: UUID,
    payload: SettlementApprove,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.approve_settlement(db, user, settlement_id)


@router.post("/settlements/{settlement_id}/pay", response_model=SettlementRead)
def pay_settlement(
    settlement_id: UUID,
    payload: SettlementPay,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.pay_settlement(db, user, settlement_id, payload.payment_reference)


@router.get("/plans", response_model=list[SubscriptionPlanRead])
def list_plans(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(SubscriptionPlan).order_by(SubscriptionPlan.code, SubscriptionPlan.version)
        )
    )


@router.post("/plans", response_model=SubscriptionPlanRead, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: SubscriptionPlanCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.configure")),
):
    return service.create_plan(db, user, payload)


@router.post("/plans/{plan_id}/activate", response_model=SubscriptionPlanRead)
def activate_plan(
    plan_id: UUID,
    payload: FinanceConfigurationAction,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.approve")),
):
    return service.activate_plan(db, user, plan_id, payload.expected_version)


@router.get("/subscriptions", response_model=list[MerchantSubscriptionRead])
def list_subscriptions(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(MerchantSubscription).order_by(MerchantSubscription.created_at.desc()).limit(200)
        )
    )


@router.post(
    "/subscriptions",
    response_model=MerchantSubscriptionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_subscription(
    payload: MerchantSubscriptionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.create_subscription(
        db, user, payload.merchant_id, payload.plan_id, payload.starts_on, payload.ends_on
    )


@router.post(
    "/subscriptions/{subscription_id}/invoices",
    response_model=SubscriptionInvoiceRead,
    status_code=status.HTTP_201_CREATED,
)
def issue_invoice(
    subscription_id: UUID,
    payload: SubscriptionInvoiceCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.issue_subscription_invoice(
        db, user, subscription_id, payload.period_start, payload.period_end
    )


@router.get("/invoices", response_model=list[SubscriptionInvoiceRead])
def list_invoices(
    db: Session = Depends(get_db), _user: User = Depends(require_permission("finance.read"))
):
    return list(
        db.scalars(
            select(SubscriptionInvoice).order_by(SubscriptionInvoice.created_at.desc()).limit(200)
        )
    )


@router.post("/invoices/{invoice_id}/payments", response_model=SubscriptionInvoiceRead)
def pay_invoice(
    invoice_id: UUID,
    payload: SubscriptionInvoicePay,
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("finance.post")),
):
    return service.pay_subscription_invoice(
        db, user, invoice_id, payload.payment_reference, payload.payment_method
    )
