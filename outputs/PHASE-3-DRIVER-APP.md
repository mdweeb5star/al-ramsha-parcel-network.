# Phase 3 — Driver Workspace Migration

**Status:** Existing native driver client is a working reference; unified-client migration is not started.  
**Specification:** [Complete Software Development Specification](AL-RAMSHA-COMPLETE-SPECIFICATION.md), section 2.1.  
**Owner decisions:** QR for delivery proof and recipient pickup; failed delivery categories are “not available to receive” or “other”, with driver notes; maximum two attempts; customer authorizes return.

## Current implementation

The legacy Android project under `android/driver/` uses Kotlin, Jetpack Compose, Retrofit, Room, WorkManager, and Android Keystore. It remains usable as a reference while these workflows are migrated into the unified React/TypeScript PWA and Capacitor Android target. Its current capabilities are:

- Email/password sign-in against the existing FastAPI access-token endpoint and a configurable API base URL.
- Driver profile, assigned station and active schedule display, station navigation through a geo intent, start/end shift, and active shift read.
- Collection and distribution session creation, barcode/QR scanning, recipient pickup QR scan, and session close.
- Online parcel intake during an active shift: sender/recipient details, up to 50 item lines with quantities, optional dimensions and special-handling notes, optional scanned tracking number, explicit active destination station, and a generated tracking QR preview. The server fixes origin to the driver's assigned station and records registration idempotently.
- Assigned delivery run and parcel detail, special-handling notes, QR delivery proof capture, failed-attempt form with required notes and the agreed reason choices, and a per-parcel display of attempts used that hides attempt controls once the server reports the two-attempt limit is reached.
- English/Arabic resources, locale direction switching, and an encrypted Room outbox/cache. WorkManager sends events in order with idempotency, device, sequence, time and schema headers; conflicts are retained for attention.

The API extension adds auditable driver shifts, driver-scoped profile/schedule/parcel lookup, intake-station lookup, and transactional parcel-intake endpoints. Intake uses existing tables and requires no new migration. Migration `0010_driver_shifts` follows `0009_event_context_links`; it has not been applied to the owner’s PostgreSQL database by this work.

## Specification coverage and remaining work

| Acceptance area | Current state | Required before Phase 3 acceptance |
|---|---|---|
| Secure login/profile and shift | Implemented in code; debug APK builds successfully | Backend integration verification, token expiry/logout behavior, and role-provisioned driver account walkthrough |
| Station schedule/location/navigation | Implemented against `/drivers/me` | Confirm schedule display and real station coordinates with operational data |
| Collection/distribution sessions and scan | Implemented against station-session APIs | Offline scan requires parcel lookup/cache first; complete offline discovery/reconciliation and device testing |
| Parcel registration, sender/recipient entry, dimensions, photos and labels | Online intake supports multiple item lines, optional scanned tracking, server label payload and QR preview | Add parcel photo capture/upload under the private-media policy, label printing/export, and offline-safe reconciliation. API-backed login/intake walkthrough remains open |
| Collection manifest and warehouse handover acknowledgment | Not implemented in app | Add an auditable driver-to-warehouse handover API and receiving acknowledgment. Existing warehouse receiving does not expose a driver acknowledgement contract |
| Warehouse receipt scan and destination parcel organization | Not implemented in app | Add driver custody/receipt and route/zone organization contracts, with server-side custody checks |
| Delivery attempts and QR proof | Run details now show the server-reported number of attempts used (out of two), and hide delivery controls when no attempts remain; UI queues QR proof and failure notes | Current client does not authenticate the QR value as a customer-issued proof. Validate proof trust model and ensure attempt-count refresh is clear after queued offline actions |
| Home delivery, COD and payment summaries | Not implemented; no server COD ledger/payment summary exists | Implement only after configurable financial rules and ledger/handover APIs are approved. Do not collect or calculate money in the client beforehand |
| Damage, loss, misassignment reporting | Not implemented in app | Add auditable incident/report endpoints and views |
| Offline use and synchronization | Encrypted queue/cache and ordered WorkManager sync implemented | Resolve conflict workflow, stale-version refresh/replay, login-expiry recovery, server acknowledgements, and run airplane-mode/duplicate/reboot/device tests |
| Arabic and English | Partial screens and resources implemented | Complete all app and server error translations, Arabic layout/accessibility review, and locale formatting review |
| Build, release and device verification | Debug APK assembled, installed, and launched on the configured API 37 emulator | Physical device verification, scanner module availability, and signed release configuration |

## Phase backlog and acceptance criteria

1. **Build and integration baseline.** Run `:app:assembleDebug`; apply migration 0010 in a reviewed local development database; verify login, driver profile, shift, schedule and assigned runs against FastAPI. **Accept when:** build succeeds, configured emulator/phone address reaches the API, permission denials are clear, and account scope cannot read another driver's runs or parcels.
2. **Session operations.** Exercise collection and distribution schedule windows, session open/close, scan idempotency, QR recipient pickup and parcel state refresh. **Accept when:** duplicate events do not duplicate scans, unauthorized station/parcel scans are rejected and surfaced as conflicts, and successful server state is refreshed.
3. **Driver parcel intake.** Add conditional private parcel photos, label printing/export, multiple item entry and offline-safe reconciliation to the online intake foundation. **Accept when:** fields and limits match backend rules, repeated submissions with the same event do not duplicate parcels, and private images remain access-controlled.
4. **Warehouse custody and route preparation.** Implement driver manifest and two-party handover/receipt, destination receipt scan, parcel organization and discrepancy report. **Accept when:** both custody sides are auditable, every parcel is reconciled, and mismatches remain unresolved until an authorized action.
5. **Delivery and return flow.** Display attempt number and two-attempt maximum; capture QR, failed reason and notes; connect customer-authorized return recording. **Accept when:** invalid QR/missing notes/third attempt are rejected, proof is attached to the correct parcel and event, and return authorization is attributable to the customer under an approved identity method.
6. **Offline reliability and security.** Add conflict-resolution affordances and server reconciliation; verify encrypted queue and token behavior, ordered retry, idempotent replay, app restart and connectivity changes. **Accept when:** offline operations remain queued without changing authoritative parcel status, no duplicate effect occurs, and the driver can resolve or escalate rejected events.
7. **Localization and release.** Complete Arabic/English copy, RTL/LTR, date/time/number formatting, accessibility, Play Services scanner setup, privacy review, and release signing. **Accept when:** both locales render fully on a supported emulator and physical device and a signed build installs/updates successfully.

## Financial and operational constraints

No rates, COD fees, delivery charges, driver payments, settlement schedules, or other financial rules are embedded. Financial behavior must use server-owned, versioned configuration and an auditable ledger. API responses remain the authority for parcel state, custody, delivery, and amounts. Driver-entered return records are not proof of customer identity until an owner-approved authentication/signature method exists.

## Verification record

- `:app:assembleDebug` succeeded on 2026-12-06 using the Android Studio bundled JDK. Current legacy APK: `android/driver/app/build/outputs/apk/debug/app-debug.apk` (14,495,430 bytes). The Compose BOM is pinned to `2026.08.00` to match the installed Android API 37.0 platform.
- The updated APK installed on emulator `emulator-5554`; `ly.alramsha.driver/.MainActivity` was the resumed activity. The intake UI rendered, and tapping “Add another item” produced a visible second item row. No parcel was submitted.
- `GET http://127.0.0.1:8000/api/v1/health/ready` returned HTTP 200 during device verification. No driver-app fatal exception appeared in the recent logcat buffer. This is emulator verification, not physical-device acceptance.
- Automated, unit, and instrumentation tests were not run for this build. The unified React/TypeScript client has not been scaffolded; this record covers the legacy driver reference only.
- Do not mark Phase 3 complete until all required acceptance criteria are implemented, built, exercised on devices, and reviewed by the owner.
