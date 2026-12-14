# Phase 9 — Integration and Testing Report

**Last updated:** 2026-12-14
**Scope:** Current implemented repository features; this report does not certify production readiness.

## Follow-up verification — 2026-12-14

Commit `f974404` passed hosted CI run `49238504549` across backend/PostgreSQL migrations, unified client, and both Android builds. Local checks passed 64 backend tests, 16 client tests, and Ruff. The support escalation worker flags overdue standard tickets through a five-minute systemd timer template; no production host has installed it and it does not send email/SMS alerts.

The Android debug target was then corrected to build against the Render test API instead of `api.example.invalid`. Local client tests passed (16), Capacitor synchronization and a forced Gradle `:app:assembleDebug --rerun-tasks` passed, and APK inspection confirmed the packaged JavaScript contains `https://alramsha-mdweeb5star-test-api.onrender.com/api/v1`. No Android device was attached to ADB, so installation and sign-in on the user's phone remain unverified. This correction is awaiting hosted CI.

## Results

### Latest incremental validation — 2026-12-13

The latest increment adds printable QR parcel labels in merchant and driver workspaces. The merchant listing now exposes the parcel UUID under existing tenant authorization so the client can fetch the protected label payload. The client renders the QR locally and provides a 100 × 150 mm print layout. Local validation passed **60 backend tests** on isolated SQLite, all **16 client tests**, Ruff for `app`, `tests`, and `alembic`, and the unified client production build. Hosted CI run `49156362976` on `aae241e` passed all four jobs: PostgreSQL 16 migrations and zone seed, backend tests, client tests/audit/build, and both Android debug APK builds. Both Render test services deployed `aae241e`: the test API reported `Deploy succeeded | Live`, migration startup completed, and `/api/v1/health/ready` returned `{"status":"ready"}`; the static client loaded its sign-in page. Local PostgreSQL remains unavailable because the Docker Desktop engine cannot be reached. Same-origin compromise, hardware-backed key storage, physical-device/scanner validation, external escalation delivery, scheduled background escalation, and production-like checks remain outstanding.

| Area | Result | Evidence / limits |
|---|---|---|
| Backend suite on SQLite | **60 passed** | Includes customer verification/privacy, support requester isolation, urgent and overdue escalation state, manager triage, status transitions, finance report CSV exports, operations, authentication, administration CSV exports, and production configuration; all tests use isolated SQLite. |
| Backend suite on PostgreSQL | **Passed in hosted CI** | Hosted disposable PostgreSQL 16; CI applied the full Alembic chain to `0023_administration_api`, seeded Tripoli service zones, then completed the backend test job successfully. The existing Render test database was not modified by CI. |
| PostgreSQL backup/restore | **Passed** | `pg_dump` from the disposable database restored into a separate empty database; restored Alembic head was `0016_journal_reversals`. This test covered database SQL only, not media, Caddy state, encryption, remote storage, retention, or disaster-recovery objectives. |
| Production backup tooling | **Bash syntax passed in hosted CI** | CI run `49153279723` ran `bash -n` for the Restic backup and restore-verification scripts. A production/offsite backup and disposable restore have not run because the production host, repository, and credentials are not provisioned. |
| Finance reconciliation | **Passed for tested paths** | New integration test rejects COD before reconciliation, enforces independent settlement approval, posts the payout journal, marks COD settled, and asserts trial-balance debits equal credits. Existing tests cover invoice, home-delivery fee, voucher, and reversal postings. This does not replace external bank or cash reconciliation. |
| Offline synchronization | **14 sync tests; encrypted storage verified** | Warehouse, driver-attempt, and station-session tests cover owner isolation, order, replay, and conflict review. Two new tests verify AES-GCM ciphertext storage and migration of version 3 records without losing queued actions. Session creation, recipient QR pickup, successful delivery, proof, fee collection, and intake remain online-only. Keys are non-extractable WebCrypto keys stored per user, not hardware-backed; no physical network-interruption or device-security test was performed. |
| API security / dependency checks | **Passed for automated coverage** | Backend auth, inactive-account, role/permission, scope, CORS, and production-config tests are included in the latest 60-test SQLite suite. `npm audit` reported zero vulnerabilities in the deployed static-site build. No external penetration test was performed. |
| Client production build | **Passed** | TypeScript check and Vite production build passed; the Android WebView assets and Capacitor plugins synchronized successfully for this increment. Merchant and driver parcel-label QR rendering is included. |
| Android emulator | **Debug package startup passed** | Current unified APK assembled with Gradle 9.8.2 and installed on emulator `emulator-5554`; `ly.alramsha.network/.MainActivity` is resumed. Earlier baseline visually checked English LTR and Arabic RTL sign-in views. No authenticated role workflow, offline network simulation, scanner/camera, physical handset, or app-store signing test was performed. |
| API latency baseline | **Recorded** | `scripts/benchmark_api.py` ran 100 sequential local readiness requests: 90.96 requests/s, median 5.86 ms, p95 25.07 ms, max 136.18 ms. This is a local smoke baseline, not a production load test or service-level objective. |
| Static lint | **Passed locally and in hosted CI** | Ruff checked `app`, `tests`, `alembic`, and tracked `scripts` in CI run `49153279723`; local Ruff also passed. |

## CI changes

`.github/workflows/ci.yml` runs the client offline-sync tests and npm dependency audit; its backend job migrates PostgreSQL 16, seeds zones, runs backend tests, and checks backup-script syntax; Android jobs assemble both targets. Hosted run `49156362976` passed all four jobs on `aae241e`. Both Render test services now deploy that commit; API readiness returned `{"status":"ready"}` and the static site served the sign-in screen. The API 37 platform uses the Android platform's `.0` minor-version package with `androidx.minorApiLevel=0`; Gradle wrappers are invoked through Bash in CI. Render's latest static build reported zero dependency vulnerabilities; a local `npm audit` refresh could not contact registry.npmjs.org because DNS resolution was unavailable, so advisories were not refreshed locally.

## Phase 9 acceptance status

Testing and recovery checks for the implemented features are repeatable and have passed locally for the listed baseline. The complete Phase 9 acceptance gate is **not yet met**: hosted CI passed for `aae241e`, and both test services deployed that commit with the API ready and client sign-in verified. The specification also requires the complete booking-to-settlement lifecycle and all role workspaces to use the same backend rules. Several Phase 3–8 user workflows remain partial, offline support is limited to selected driver and warehouse actions, and only an emulator—not a physical field device—was checked. Print CSS and QR generation were verified in code/build tests but not on a physical printer. Final end-to-end acceptance is pending those product workflows.

Other unverified areas include concurrent/load performance against approved targets, external security assessment, real-world financial source reconciliation, backup encryption and media restore, and production-like device/network conditions. No thresholds or business rules were invented for these checks.
