from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FinanceConfigurationCreate(BaseModel):
    key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_.-]+$")
    value: dict
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("invalid_effective_window")
        return self


class FinanceConfigurationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    key: str
    version: int
    value: dict
    status: str
    effective_from: date | None
    effective_to: date | None
    created_by: UUID
    approved_by: UUID | None
    created_at: datetime


class FinanceConfigurationAction(BaseModel):
    expected_version: int = Field(ge=1)


class HomeDeliveryPaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    parcel_id: UUID
    payer_type: str
    amount_dinars: str
    currency: str
    payment_method: str
    delivery_event_id: UUID
    collected_by: UUID
    collected_at: datetime
    journal_id: UUID


class FinancialAccountCreate(BaseModel):
    code: str = Field(min_length=2, max_length=60, pattern=r"^[A-Z0-9_.-]+$")
    name: str = Field(min_length=1, max_length=160)
    account_type: Literal["asset", "liability", "equity", "revenue", "expense"]
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    merchant_id: UUID | None = None


class FinancialAccountRead(FinancialAccountCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    is_active: bool


class JournalLineInput(BaseModel):
    account_id: UUID
    side: Literal["debit", "credit"]
    amount_minor: int = Field(gt=0)


class JournalCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=120)
    reference_type: str = Field(min_length=2, max_length=40)
    reference_id: str | None = Field(default=None, max_length=80)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    description: str = Field(min_length=2, max_length=500)
    lines: list[JournalLineInput] = Field(min_length=2, max_length=50)


class FinancialJournalLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    account_id: UUID
    side: str
    amount_minor: int


class FinancialJournalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    idempotency_key: str
    reference_type: str
    reference_id: str | None
    currency: str
    description: str
    posted_by: UUID
    posted_at: datetime
    lines: list[FinancialJournalLineRead] = Field(default_factory=list)


class JournalReversalCreate(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class JournalReversalApprove(BaseModel):
    expected_status: Literal["draft"] = "draft"


class JournalReversalPost(BaseModel):
    expected_status: Literal["approved"] = "approved"
    payment_reference: str = Field(min_length=1, max_length=120)


class JournalReversalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    source_journal_id: UUID
    reason: str
    status: str
    created_by: UUID
    approved_by: UUID | None
    posted_by: UUID | None
    payment_reference: str | None
    reversal_journal_id: UUID | None
    approved_at: datetime | None
    posted_at: datetime | None


class FinancialVoucherCreate(BaseModel):
    kind: Literal["operating_expense", "driver_payment"]
    amount_minor: int = Field(gt=0, le=9_223_372_036_854_775_807)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    description: str = Field(min_length=3, max_length=500)
    debit_account_id: UUID
    credit_account_id: UUID
    driver_id: UUID | None = None

    @model_validator(mode="after")
    def driver_only_for_payments(self):
        if (self.kind == "driver_payment") != (self.driver_id is not None):
            raise ValueError("driver_id_required_only_for_driver_payment")
        return self


class FinancialVoucherApprove(BaseModel):
    expected_status: Literal["draft"] = "draft"


class FinancialVoucherPay(BaseModel):
    expected_status: Literal["approved"] = "approved"
    payment_reference: str = Field(min_length=1, max_length=120)


class FinancialVoucherRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    kind: str
    amount_minor: int
    currency: str
    description: str
    debit_account_id: UUID
    credit_account_id: UUID
    driver_id: UUID | None
    payment_reference: str | None
    status: str
    proposed_by: UUID
    approved_by: UUID | None
    paid_by: UUID | None
    approved_at: datetime | None
    paid_at: datetime | None
    journal_id: UUID | None


class TrialBalanceLine(BaseModel):
    account_id: UUID
    account_code: str
    account_name: str
    account_type: str
    currency: str
    debits_minor: int
    credits_minor: int
    net_debit_minor: int


class TrialBalanceRead(BaseModel):
    period_start: date | None
    period_end: date | None
    lines: list[TrialBalanceLine]
    totals_by_currency: dict[str, dict[str, int]]


class GeneralLedgerEntryRead(BaseModel):
    journal_id: UUID
    journal_line_id: UUID
    posted_at: datetime
    reference_type: str
    reference_id: str | None
    description: str
    currency: str
    side: Literal["debit", "credit"]
    amount_minor: int
    running_net_debit_minor: int


class GeneralLedgerRead(BaseModel):
    account_id: UUID
    account_code: str
    account_name: str
    account_type: str
    currency: str
    period_start: date | None
    period_end: date | None
    opening_net_debit_minor: int
    period_debits_minor: int
    period_credits_minor: int
    closing_net_debit_minor: int
    offset: int
    limit: int
    total: int
    entries: list[GeneralLedgerEntryRead]


class SubscriptionPlanCreate(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Z0-9_.-]+$")
    name: str = Field(min_length=1, max_length=120)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    monthly_fee_minor: int | None = Field(default=None, ge=0)
    parcel_allowance: int | None = Field(default=None, ge=0)
    rules: dict = Field(default_factory=dict)
    effective_from: date | None = None
    effective_to: date | None = None


class SubscriptionPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    version: int
    name: str
    currency: str | None
    monthly_fee_minor: int | None
    parcel_allowance: int | None
    rules: dict
    status: str
    effective_from: date | None
    effective_to: date | None
    created_by: UUID
    approved_by: UUID | None


class MerchantSubscriptionCreate(BaseModel):
    merchant_id: UUID
    plan_id: UUID
    starts_on: date
    ends_on: date


class MerchantSubscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    merchant_id: UUID
    plan_id: UUID
    starts_on: date
    ends_on: date
    status: str
    created_by: UUID


class SubscriptionInvoiceCreate(BaseModel):
    period_start: date
    period_end: date


class SubscriptionInvoicePay(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=120)
    payment_method: str = Field(min_length=2, max_length=40)


class SubscriptionInvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    subscription_id: UUID
    period_start: date
    period_end: date
    amount_minor: int
    subscription_fee_minor: int
    home_delivery_fees_minor: int
    currency: str
    status: str
    payment_reference: str | None
    payment_method: str | None
    issued_journal_id: UUID | None
    journal_id: UUID | None
    paid_by: UUID | None
    paid_at: datetime | None


class CodExpectedCreate(BaseModel):
    parcel_id: UUID
    expected_amount_minor: int = Field(gt=0)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")


class CodCollect(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=120)
    actual_amount_minor: int = Field(ge=0)
    collection_method: str = Field(min_length=2, max_length=40)


class CodTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    parcel_id: UUID
    merchant_id: UUID
    expected_amount_minor: int
    collected_amount_minor: int | None
    currency: str
    collection_method: str | None
    status: str
    collected_by: UUID | None
    collected_at: datetime | None
    journal_id: UUID | None


class CashHandoverCreate(BaseModel):
    cod_transaction_ids: list[UUID] = Field(min_length=1, max_length=500)


class CashHandoverAction(BaseModel):
    expected_status: Literal["submitted"] = "submitted"
    received_amount_minor: int = Field(ge=0)


class CashHandoverRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    currency: str
    total_amount_minor: int
    received_amount_minor: int | None
    status: str
    submitted_by: UUID
    accepted_by: UUID | None
    accepted_at: datetime | None


class SettlementCreate(BaseModel):
    merchant_id: UUID
    cod_transaction_ids: list[UUID] = Field(min_length=1, max_length=500)


class SettlementApprove(BaseModel):
    expected_status: Literal["draft"] = "draft"


class SettlementPay(BaseModel):
    payment_reference: str = Field(min_length=1, max_length=120)


class SettlementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    merchant_id: UUID
    currency: str
    amount_minor: int
    status: str
    payment_reference: str | None
    created_by: UUID
    approved_by: UUID | None
    paid_by: UUID | None
    approved_at: datetime | None
    paid_at: datetime | None
