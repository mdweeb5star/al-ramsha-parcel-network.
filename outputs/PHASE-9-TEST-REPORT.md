# Phase 9 — Integration and Testing Report

**Last updated:** 2026-12-13
**Scope:** Current implemented repository features; this report does not certify production readiness.

## Results

### Latest incremental validation — 2026-12-13

The signed-in password-change endpoint adds an API test for current-password validation, token revocation, and the replacement password. The read-only general ledger adds two tests for period balances, pagination, running totals, access control, and invalid periods. Merchant bulk registration and subscription summary tenant isolation are covered by the merchant integration test. The public tracking privacy boundary has a test that checks customer identity/contact/address and event notes are excluded. The full backend suite reports **46 passed** on isolated SQLite; the targeted Phase 1 suite reports **11 passed**. The current client suite reports **14 passed** (two CSV parser and twelve offline outbox tests), including per-user/per-session offline driver scan queueing and conflict handling. The unified production build and Android web-asset sync pass. The station-session eligible-parcel API test verifies station/session filtering and excludes personal data. Current Gradle Android assembly remains unverified because Gradle previously reported its Capacitor Android project path as unavailable. The older APK had previously installed and launched on Android 37 emulator `emulator-5554`. Merchant backend commit `375e0f0` is deployed to Render API deployment `dep-dcf7c15g1s2s739mg3lg`. Guest tracking commit `0f81879` is live on Render web deployment `dep-dcf7gr40916s73a5gg2g`; the pre-login tracking screen was verified and an intentionally unknown tracking ID returned the expected not-found message. API `/api/v1/health/ready` returned `{"status":"ready"}` after deployment. PostgreSQL tests have not been rerun since migration `0019_warehouse_inventory_read`; local PostgreSQL could not be contacted because Docker Desktop's Linux engine was stopped.

| Area | Result | Evidence / limits |
|---|---|---|
| Backend suite on SQLite | **45 passed** | Full suite includes signed-in password-change authorization and token revocation plus general-ledger report period, pagination, and access checks; all tests use isolated SQLite. |
| Backend suite on PostgreSQL | **37 passed** | Disposable PostgreSQL 17 container; the complete Alembic chain migrated to `0016_journal_reversals` first. The pre-existing local development database was not used by this run. |
| PostgreSQL backup/restore | **Passed** | `pg_dump` from the disposable database restored into a separate empty database; restored Alembic head was `0016_journal_reversals`. This test covered database SQL only, not media, Caddy state, encryption, remote storage, retention, or disaster-recovery objectives. |
| Finance reconciliation | **Passed for tested paths** | New integration test rejects COD before reconciliation, enforces independent settlement approval, posts the payout journal, marks COD settled, and asserts trial-balance debits equal credits. Existing tests cover invoice, home-delivery fee, voucher, and reversal postings. This does not replace external bank or cash reconciliation. |
| Offline synchronization | **12 client tests passed** | Six warehouse tests cover IndexedDB isolation, ownership, ordering, replay with the same event/payload, permanent conflict requiring review, and transient outage pause. Three driver failed-attempt tests cover per-user queueing, replay with original event ID, and stale/sequence-conflict review. Three station-session tests cover per-user/session reference cache, stable scan replay, and stale/permanent conflict review. Session creation, recipient QR pickup, successful delivery, proof, fee collection, and intake remain online-only. The cached parcel references contain tracking code and version only. No encrypted local storage or physical network interruption test was performed. |
| API security / dependency checks | **Passed for automated coverage** | Backend auth, inactive-account, role/permission, scope, CORS, and production-config tests are included in the latest 45-test SQLite suite. `npm audit` reported zero vulnerabilities in the deployed static-site build. No external penetration test was performed. |
| Client production build | **Passed** | TypeScript check and Vite production build passed; the Android WebView assets and Capacitor plugins synchronized successfully for this increment. |
| Android emulator | **Debug package startup passed** | Latest schedule-manager APK installed on Android 37 emulator `emulator-5554` and `ly.alramsha.network/.MainActivity` resumed. Earlier baseline visually checked English LTR and Arabic RTL sign-in views. No authenticated role workflow, offline network simulation, scanner/camera, physical handset, or app-store signing test was performed. |
| API latency baseline | **Recorded** | `scripts/benchmark_api.py` ran 100 sequential local readiness requests: 90.96 requests/s, median 5.86 ms, p95 25.07 ms, max 136.18 ms. This is a local smoke baseline, not a production load test or service-level objective. |
| Static lint | **Passed** | `ruff check app tests alembic scripts`. |

## CI changes

`.github/workflows/ci.yml` runs the client offline-sync tests and npm dependency audit; its backend job migrates PostgreSQL 16, runs backend tests, builds the web target, and assembles both Android targets. Hosted CI has not been run to validate this latest commit. The current npm audit attempt could not contact registry.npmjs.org because DNS resolution was unavailable; dependency advisories were not refreshed.

## Phase 9 acceptance status

Testing and recovery checks for the implemented features are repeatable and have passed locally for the listed baseline. The complete Phase 9 acceptance gate is **not yet met**: the specification requires the complete booking-to-settlement lifecycle and all role workspaces to use the same backend rules. Several Phase 3–8 user workflows remain partial, offline support is limited to selected driver and warehouse actions, and only an emulator—not a physical field device—was checked. Final end-to-end acceptance is pending those product workflows.

Other unverified areas include concurrent/load performance against approved targets, external security assessment, real-world financial source reconciliation, backup encryption and media restore, and production-like device/network conditions. No thresholds or business rules were invented for these checks.
