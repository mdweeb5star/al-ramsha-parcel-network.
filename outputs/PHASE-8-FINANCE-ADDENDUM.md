# Phase 8 Finance Implementation Addendum

**Status:** Configurable backend workflows; not production-ready accounting.  
**Current repository migration head:** `0025_manifest_variance_escalation`
**Currency rule:** Amounts are caller-entered integer minor units. LYD fee APIs show dinars; this project represents LYD as 1,000 subunits per dinar.

## Home-delivery fee

The owner selected a configured flat fee of 10.000 LYD and either the recipient or merchant as payer.

- Recipient payer: the driver records a payment method at the door. Successful QR-proven delivery, the cash/revenue journal, and the payment record commit atomically.
- Merchant payer: successful QR-proven delivery records one charge for the parcel. It is included in the merchant's monthly subscription invoice, with a separate home-delivery amount on the invoice. A monthly invoice containing LYD charges requires an LYD plan. A charge cannot be billed twice.
- Failed attempts do not produce a fee.

The active `home_delivery_fee` configuration and account mappings remain maker-checker controlled. Prices are not seeded by a migration.

## Expense and driver-payment vouchers

These provide a manual, auditable posting path without inventing compensation or expense rules.

1. A finance poster creates a voucher at `POST /api/v1/finance/vouchers`. It must name a positive amount, currency, description, expense debit account, cash/asset credit account, and—only for a driver payment—the driver user. Both accounts must be active and use the same currency.
2. A different finance approver approves at `POST /api/v1/finance/vouchers/{voucher_id}/approve`.
3. A finance poster other than the proposer pays at `POST /api/v1/finance/vouchers/{voucher_id}/pay`, providing the payment reference. The service posts a balanced journal entry. Repeating approval/payment by the same actor is idempotent; a different payment reference conflicts.
4. Read vouchers at `GET /api/v1/finance/vouchers`.

Amounts and accounts are explicit per voucher. This feature does not calculate per-driver rates, expense eligibility, commissions, taxes, or budgets.

## Ledger report

`GET /api/v1/finance/reports/trial-balance` returns debit totals, credit totals, and net debit by account and currency. Optional `period_start` and `period_end` dates filter posted journal entries. Totals are separated by currency; currencies are never combined.

## Exact journal reversal

- `POST /api/v1/finance/journals/{journal_id}/reversals` creates a draft with a reason. A source journal can have only one reversal request.
- A different user with `finance.reverse` approves through `POST /api/v1/finance/reversals/{id}/approve`.
- A user with `finance.post` posts through `POST /api/v1/finance/reversals/{id}/post`, supplying a reference. The service creates a new balanced journal with the original lines reversed; it never edits or deletes the source.
- Replays with the same reference are safe. Reversal-of-reversal and partial amounts are rejected/not supported.
- The owner-approved refund rule is exact full reversal only with manager approval; there is no automatic eligibility decision and no partial reversal. This is an auditable ledger correction primitive, not a payment-provider refund, and it does not prove money was returned to a customer.

## Configured local finance setup

- Six shared LYD accounts separate door cash, home-delivery revenue, subscription collections cash/revenue, COD collection cash, and merchant settlement cash. Merchant `TEST-77` also has its own subscription receivable asset and COD payable liability accounts. No opening balances were created.
- Seven active maker-checker configurations map those accounts for door delivery, subscriptions, COD, and merchant settlement, and set recipient door delivery to 10.000 LYD. The finance manager created the drafts; the platform administrator approved them. The `TEST-77` COD payable account is configured; each additional merchant needs its own `MERCHANT_COD_PAYABLE` liability account.
- Starter, Growth, and Business plans are active as configured above. The screenshot’s effective-per-parcel figures are informational; the exact quotients for Growth (300/110) and Business (600/250) do not match the displayed rounded figures, and the system bills only the monthly fee and allowance.
- The local database contains merchant `TEST-77` (legal name `Test 77`, status pending), using a code derived from the supplied name. Its Starter subscription runs 2027-01-01 through 2027-02-28. Invoice `INV-ECD01A89FB1B` covers 2027-02-01 through 2027-02-28 for 200.000 LYD and is `issued` (unpaid); no email delivery or payment was recorded. These are local records, not migration seeds; configure other environments separately and verify the chart of accounts first.

## Remaining decisions and safeguards

- Starter, Growth, and Business plans are now configured from the owner-provided table (200 LYD/50 parcels; 300 LYD/110; 600 LYD/250) and independently approved in the local development database, effective 2026-12-07. Enterprise remains negotiated and is not activated. Merchant `TEST-77` has a `MERCHANT_SUBSCRIPTION_RECEIVABLE` account and an issued February 2027 Starter invoice for 200.000 LYD; the invoice remains unpaid. Overage rules remain unconfigured.
- The owner approved exact full-journal reversals with manager approval only; no automatic eligibility or partial refund is supported. A reversal is not a payment-provider refund and does not prove money was returned to a customer.
- For missing, extra, or damaged parcels, the owner approved recording and escalation only, with no financial adjustment. COD, cash-handover, and settlement monetary variance outcomes and responsibility assignment are still unspecified and must not be silently written off.
- Expense categories, required evidence, driver compensation rules, settlement calendar, financial report formats, taxes, and payment-provider reconciliation still need owner approval.
- Review account mappings and verify balances against an accountant-approved opening ledger before using live financial data.

Migrations `0013_merchant_home_bill`, `0014_finance_vouchers`, `0015_finance_manager_payout`, and `0016_journal_reversals` add these workflows while retaining existing invoices and financial history.
