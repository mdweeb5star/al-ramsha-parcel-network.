# Phase 9 — Integration and Testing Report

**Last updated:** 2026-12-13
**Scope:** Current implemented repository features; this report does not certify production readiness.

## Results

### Latest incremental validation — 2026-12-13

The latest incremental changes add protected administration exports and a tenant-scoped merchant shipment CSV export. The export emits tracking number, status, version, and creation time only; it omits customer details, caps each request at 2,000 rows, neutralizes spreadsheet formulas, and disables caching. Local validation on the merchant export increment passed **60 backend tests** on isolated SQLite, all **14 client tests**, Ruff, and the unified client production build. Its focused network test reports **4 passed**. Hosted CI run `49143492306` on commit `79a45d4` completed successfully across all four jobs, including PostgreSQL migration/tests and both Android debug builds; Render test API and web were deployed on that commit. Render API readiness returned HTTP 200 and its protected admin CSV endpoint returned HTTP 401 without authentication, as expected. The newest merchant export increment is not yet in hosted CI or Render. A direct authenticated query of the Render migration revision was not performed. Local PostgreSQL remains unavailable because the Docker Desktop engine cannot be reached. Physical-device validation, external escalation delivery, scheduled background escalation, and production-like checks remain outstanding.

| Area | Result | Evidence / limits |
|---|---|---|
| Backend suite on SQLite | **60 passed** | Includes customer verification/privacy, support requester isolation, urgent and overdue escalation state, manager triage, status transitions, finance, operations, authentication, administration CSV exports, and production configuration; all tests use isolated SQLite. |
| Backend suite on PostgreSQL | **Passed in hosted CI** | Hosted disposable PostgreSQL 16; CI applied the full Alembic chain to `0023_administration_api`, seeded Tripoli service zones, then completed the backend test job successfully. The existing Render test database was not modified by CI. |
| PostgreSQL backup/restore | **Passed** | `pg_dump` from the disposable database restored into a separate empty database; restored Alembic head was `0016_journal_reversals`. This test covered database SQL only, not media, Caddy state, encryption, remote storage, retention, or disaster-recovery objectives. |
| Finance reconciliation | **Passed for tested paths** | New integration test rejects COD before reconciliation, enforces independent settlement approval, posts the payout journal, marks COD settled, and asserts trial-balance debits equal credits. Existing tests cover invoice, home-delivery fee, voucher, and reversal postings. This does not replace external bank or cash reconciliation. |
| Offline synchronization | **12 client tests passed** | Six warehouse tests cover IndexedDB isolation, ownership, ordering, replay with the same event/payload, permanent conflict requiring review, and transient outage pause. Three driver failed-attempt tests cover per-user queueing, replay with original event ID, and stale/sequence-conflict review. Three station-session tests cover per-user/session reference cache, stable scan replay, and stale/permanent conflict review. Session creation, recipient QR pickup, successful delivery, proof, fee collection, and intake remain online-only. The cached parcel references contain tracking code and version only. No encrypted local storage or physical network interruption test was performed. |
| API security / dependency checks | **Passed for automated coverage** | Backend auth, inactive-account, role/permission, scope, CORS, and production-config tests are included in the latest 60-test SQLite suite. `npm audit` reported zero vulnerabilities in the deployed static-site build. No external penetration test was performed. |
| Client production build | **Passed** | TypeScript check and Vite production build passed; the Android WebView assets and Capacitor plugins synchronized successfully for this increment. |
| Android emulator | **Debug package startup passed** | Current unified APK assembled with Gradle 9.8.2 and installed on emulator `emulator-5554`; `ly.alramsha.network/.MainActivity` is resumed. Earlier baseline visually checked English LTR and Arabic RTL sign-in views. No authenticated role workflow, offline network simulation, scanner/camera, physical handset, or app-store signing test was performed. |
| API latency baseline | **Recorded** | `scripts/benchmark_api.py` ran 100 sequential local readiness requests: 90.96 requests/s, median 5.86 ms, p95 25.07 ms, max 136.18 ms. This is a local smoke baseline, not a production load test or service-level objective. |
| Static lint | **Passed in hosted CI** | Ruff checked `app`, `tests`, `alembic`, and tracked `scripts` as part of CI run `49137003420`. |

## CI changes

`.github/workflows/ci.yml` runs the client offline-sync tests and npm dependency audit; its backend job migrates PostgreSQL 16, seeds zones, and runs backend tests, and Android jobs assemble both targets. Hosted run `49143492306` passed all four jobs on `79a45d4`. The merchant shipment export change passes local tests but is awaiting a CI run. The API 37 platform uses the Android platform's `.0` minor-version package with `androidx.minorApiLevel=0`; Gradle wrappers are invoked through Bash in CI. Render's latest static build reported zero dependency vulnerabilities; a local `npm audit` refresh could not contact registry.npmjs.org because DNS resolution was unavailable, so advisories were not refreshed locally.

## Phase 9 acceptance status

Testing and recovery checks for the implemented features are repeatable and have passed locally for the listed baseline. The complete Phase 9 acceptance gate is **not yet met**: the specification requires the complete booking-to-settlement lifecycle and all role workspaces to use the same backend rules. Several Phase 3–8 user workflows remain partial, offline support is limited to selected driver and warehouse actions, and only an emulator—not a physical field device—was checked. Final end-to-end acceptance is pending those product workflows.

Other unverified areas include concurrent/load performance against approved targets, external security assessment, real-world financial source reconciliation, backup encryption and media restore, and production-like device/network conditions. No thresholds or business rules were invented for these checks.
