# Remaining Work and Readiness Status

Updated: 2026-12-14

## Completed in this implementation pass

- Added a bilingual public list of active city/zone service areas at `GET /api/v1/public/service-zones` and show the supplied Tripoli T01–T08 coverage in the customer workspace.
- Merchant parcels use the merchant's active monthly subscription and reserve one parcel from that plan's allowance, regardless of destination zone. No separate per-zone shipping price is configured or posted.
- The customer workspace explains the merchant subscription policy and does not present a zone-priced quote. Individual customer self-service booking remains disabled because the supplied subscription plans are merchant subscriptions.
- Granted `finance.reverse` to the `finance_manager` role by migration. Existing reversal logic enforces exact full-journal reversal, independent checker approval, and separate posting permission. No automatic refund eligibility or partial refund was added.
- Added one idempotent warehouse-manifest variance escalation to the existing urgent manager support queue. The escalation includes missing, extra, and damaged tracking numbers, is linked to the manifest, and expressly makes no financial adjustment.
- Added a PostgreSQL row-locked support escalation worker, CLI command, and five-minute systemd timer template. It flags overdue standard tickets without requiring someone to open the support workspace; external email/SMS delivery is not configured.
- Fixed the Android debug build to bundle the Render test API base URL instead of the placeholder host. The regenerated APK contains the expected URL, and the owner has since reported successful Android sign-in.
- Fixed the Render API CORS configuration to allow the Capacitor WebView's exact `https://localhost` origin. The API service was updated and deployed commit `85c39aa` on 2026-12-14; Render reported deployment success and its readiness check returned HTTP 200.
- The owner reports that the Android phone camera successfully scanned a QR code. This verifies a basic physical-device scan path; role-specific scan flows and offline synchronization have not yet been field-accepted.
- Updated the production backup retention to 30 daily snapshots and added a daily Africa/Tripoli systemd timer template. The Hetzner runbook states the approved RPO (24 hours), RTO (8 hours), and restore verification requirement.

## Verification run locally

- Backend: Ruff passed; full pytest suite passed (SQLite-backed local tests). PostgreSQL migration execution was not performed locally because Docker Desktop's Linux engine is unavailable in this session.
- Client: 16 tests passed; TypeScript/Vite production build passed.
- Alembic reports one head: `0025_manifest_variance_escalation`.
- Git diff whitespace check passed.
- Unified Android now includes a Capacitor bridge to Google ML Kit Code Scanner, with camera scan actions for parcel station scans, recipient pickup QR, and delivery proof QR. Manual entry remains available. Android asset sync and `:app:assembleDebug` succeeded; APK: `client/unified/android/app/build/outputs/apk/debug/app-debug.apk`.
- After the API URL correction, a forced Gradle rebuild succeeded and the generated APK was inspected to confirm the correct endpoint is packaged. `adb devices -l` found no connected phone, so physical installation/sign-in is still unverified.
- An emulator boot was attempted, but it did not become available within 120 seconds. No physical phone was connected, so camera operation, permissions on a real handset, and end-to-end QR capture still require device verification.

CI runs the complete Alembic chain and tests against PostgreSQL 16. The additive migrations must pass that CI job before they are applied to the Render test database.

## Still blocked on real-world inputs or access

### Individual customer parcel booking

- The owner chose monthly merchant subscriptions across T01–T08 instead of per-zone shipping amounts. Individual-customer self-service booking is not enabled; merchant shipments continue to use the active monthly plan and allowance.

### Remaining mobile device acceptance

- Basic camera QR scanning has been owner-reported as successful on a physical Android phone. Full driver and warehouse workflow checks, offline queue/replay and conflict recovery, and signed-release testing remain. No emulator can substitute for those physical-device checks.

### Production hosting, monitoring, and backups

- The supplied Render URL is a Render dashboard service/deploy URL, not an owned public domain. Production target remains the previously selected Hetzner Nuremberg host; no production server, DNS records, firewall, or TLS certificate have been provisioned.
- Production domain and monthly spending cap are not supplied. Do not create paid Hetzner resources until both are explicitly set.
- Hetzner Object Storage bucket, dedicated S3 credentials, encrypted Restic repository password, and provider billing alerts remain unconfigured. The daily backup systemd files are templates only; no successful upload or isolated restore has been observed.
- Production monitoring and delivery of alerts to the manager are not active. Configure an external/hosted monitor to check `/api/v1/health/ready` and the backup timer/snapshot freshness, with notifications to `mdweeb5star@gmail.com`.
- The scheduled support worker is a template and has not been installed on a production host. It updates the manager queue only; email/SMS alerts remain an infrastructure integration.

## Operations policy recorded

- Refunds: exact full reversal only, independent manager approval, no automatic eligibility determination, no partial refunds.
- Warehouse variance: record and escalate to the manager queue only; no financial adjustment.
- Backup target: daily, 30-day retention, RPO 24 hours, RTO 8 hours.
- Production manager contact: `mdweeb5star@gmail.com`; coverage is 09:00–19:00 Africa/Tripoli.

The system is not production-ready until the inputs above are supplied, PostgreSQL migrations pass CI and the test database, and production deployment plus real-device and restore drills are verified.
