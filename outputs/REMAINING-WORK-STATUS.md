# Remaining Work and Readiness Status

Updated: 2026-12-13

## Completed in this implementation pass

- Added a bilingual public list of active city/zone service areas and an authenticated individual-customer shipping quote endpoint: `GET /api/v1/public/service-zones` and `POST /api/v1/customers/me/shipping-quotes`.
- Quotes require an active, maker/checker-approved `customer_shipping_rates` finance configuration with LYD amounts and a rate for the exact origin/destination city and zone. Quotes do not create parcels, invoices, charges, or ledger postings.
- The customer workspace now lets customers request a route quote and clearly states that parcel booking/payment remains disabled until rates and the payment method are configured.
- Granted `finance.reverse` to the `finance_manager` role by migration. Existing reversal logic enforces exact full-journal reversal, independent checker approval, and separate posting permission. No automatic refund eligibility or partial refund was added.
- Added one idempotent warehouse-manifest variance escalation to the existing urgent manager support queue. The escalation includes missing, extra, and damaged tracking numbers, is linked to the manifest, and expressly makes no financial adjustment.
- Updated the production backup retention to 30 daily snapshots and added a daily Africa/Tripoli systemd timer template. The Hetzner runbook states the approved RPO (24 hours), RTO (8 hours), and restore verification requirement.

## Verification run locally

- Backend: Ruff passed; full pytest suite passed (SQLite-backed local tests). PostgreSQL migration execution was not performed locally because Docker Desktop's Linux engine is unavailable in this session.
- Client: 16 tests passed; TypeScript/Vite production build passed.
- Alembic reports one head: `0025_manifest_variance_escalation`.
- Git diff whitespace check passed.
- Unified Android now includes a Capacitor bridge to Google ML Kit Code Scanner, with camera scan actions for parcel station scans, recipient pickup QR, and delivery proof QR. Manual entry remains available. Android asset sync and `:app:assembleDebug` succeeded; APK: `client/unified/android/app/build/outputs/apk/debug/app-debug.apk`.
- An emulator boot was attempted, but it did not become available within 120 seconds. No physical phone was connected, so camera operation, permissions on a real handset, and end-to-end QR capture still require device verification.

CI runs the complete Alembic chain and tests against PostgreSQL 16. The additive migrations must pass that CI job before they are applied to the Render test database.

## Still blocked on real-world inputs or access

### Customer parcel booking

- Actual LYD city/zone rates have not been supplied. No prices are seeded or assumed.
- Payment method and collection point have not been supplied. Therefore the system provides quotes only and does not create chargeable individual-customer bookings.

### Device/scanner verification

- A physical Android device with camera permission and a real QR label must be connected for scanner and offline synchronization acceptance checks. A virtual emulator does not verify camera hardware or physical scanner behavior.

### Production hosting, monitoring, and backups

- The supplied Render URL is a Render dashboard service/deploy URL, not an owned public domain. Production target remains the previously selected Hetzner Nuremberg host; no production server, DNS records, firewall, or TLS certificate have been provisioned.
- Production domain and monthly spending cap are not supplied. Do not create paid Hetzner resources until both are explicitly set.
- Hetzner Object Storage bucket, dedicated S3 credentials, encrypted Restic repository password, and provider billing alerts remain unconfigured. The daily backup systemd files are templates only; no successful upload or isolated restore has been observed.
- Production monitoring and delivery of alerts to the manager are not active. Configure an external/hosted monitor to check `/api/v1/health/ready` and the backup timer/snapshot freshness, with notifications to `mdweeb5star@gmail.com`.

## Operations policy recorded

- Refunds: exact full reversal only, independent manager approval, no automatic eligibility determination, no partial refunds.
- Warehouse variance: record and escalate to the manager queue only; no financial adjustment.
- Backup target: daily, 30-day retention, RPO 24 hours, RTO 8 hours.
- Production manager contact: `mdweeb5star@gmail.com`; coverage is 09:00–19:00 Africa/Tripoli.

The system is not production-ready until the inputs above are supplied, PostgreSQL migrations pass CI and the test database, and production deployment plus real-device and restore drills are verified.
