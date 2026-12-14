# Al-Ramsha Unified Application and API

Production hosting target: [Hetzner Cloud in Nuremberg, Germany](deploy/hetzner/README.md). The server, DNS, and backup bucket have not yet been provisioned.

For temporary Render testing, the repository includes a free-tier [Render Blueprint](render.yaml) with a static client, API service, and PostgreSQL database in Frankfurt. Follow the [Render test deployment guide](deploy/render-testing.md). Free service media can be ephemeral and the Render free database expires after 30 days. This is for disposable test data only; it does not replace the production deployment plan.

Al-Ramsha shared FastAPI backend and operational API slices. The owner selected one role-based client application with Android and browser/PWA targets. The unified client shell and role screens are in `client/unified/`; `android/driver/` remains the legacy driver reference during migration. See the [unified application decision](outputs/UNIFIED-APPLICATION-ARCHITECTURE.md), [complete specification](outputs/AL-RAMSHA-COMPLETE-SPECIFICATION.md), [technical architecture](outputs/TECHNICAL-ARCHITECTURE.md), and [requirements crosswalk](outputs/REQUIREMENTS-CROSSWALK.md).

The project-local Node/npm toolchain is stored under ignored `.tools/`. From project PowerShell, run npm commands through `scripts\npm.cmd`, for example `.\scripts\npm.cmd --version`; this does not depend on PowerShell script policy or the machine-wide PATH.

## Local setup

Requires Python 3.12+, Docker Compose, and (for local test execution) a virtual environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
docker compose up -d db
alembic upgrade head
uvicorn app.main:app --reload
```

Open `http://localhost:8000/docs`. Run automated tests with `pytest`; run style checks with `ruff check .`.

## Unified client (local development)

Start the API in one PowerShell window using the setup commands above. In a second PowerShell window from the project root:

```powershell
Set-Location .\client\unified
..\..\scripts\npm.cmd install
..\..\scripts\npm.cmd run dev
```

Open the Vite URL printed by the command (normally `http://localhost:5173`). The development server proxies `/api/v1` to `http://127.0.0.1:8000`. Sign in with an existing API account; `/auth/me` supplies the authorized workspaces. The client includes Driver, Operations, Warehouse, Merchant, Customer, Support, and Finance screens. The driver workspace supports parcel intake on an active shift, with an automatically generated label and no merchant or financial charge attached. Failed delivery attempts can be queued offline. Drivers can also cache eligible parcel references for an already-open station session and queue collection/distribution scans offline; opening the session and recipient pickup QR scans still require connectivity. Browser/WebView IndexedDB payloads use AES-GCM with non-extractable per-user WebCrypto keys and an atomic migration from version 3 plaintext records; the keys are not hardware-backed. The finance screen is an initial setup surface; use `/docs` for API workflows that do not have a client flow yet. The Customer screen provides verified own-parcel view and public tracking without personal details. Customers and merchant users can create requester-scoped support tickets; support managers triage status and messages in the Support workspace. Standard escalation is flagged after one coverage hour (daily 09:00–19:00 Tripoli assumed); external alert delivery is not configured. A five-minute systemd worker template can flag overdue tickets on the production host after installation. The shared client builds for Android through Capacitor. The legacy native driver app remains a migration reference; hardware-backed offline key storage and full device acceptance remain outstanding.

### Build the Android test app

From the project root in PowerShell, build the WebView assets with the test API URL and sync them into Capacitor before assembling the APK:

```powershell
Set-Location .\client\unified
..\..\scripts\npm.cmd run android:sync:test
Set-Location .\android
.\gradlew.bat :app:assembleDebug
```

The test build uses `client/unified/.env.android-test`. Production/release builds must be built with the approved production API base URL; do not install the test APK for live operations.

Login accepts an email for any active user, or a phone number for a driver with an active driver profile. Phone matching normalizes Libya local numbers beginning with `0` to `+218` and accepts international numbers. A phone number must resolve to exactly one active driver. Password reset accepts the registered email or the driver phone; it returns a generic confirmation either way. Email reset uses `BREVO_API_KEY`; SMS reset requires the separately scoped `BREVO_SMS_API_KEY`, a configured Brevo transactional SMS sender in `BREVO_SMS_SENDER`, SMS service access/credits, and the driver’s correct reachable phone number. Keep both provider keys in Render secrets. Phone reset stays unavailable until all SMS settings are present.

### Unified Android target

From `client\unified` in PowerShell, set the API URL and build/sync the shared app bundle:

```powershell
$env:VITE_API_BASE_URL = 'http://10.0.2.2:8000/api/v1' # Android emulator talking to local API
..\..\scripts\npm.cmd run android:sync
Set-Location .\android
..\gradlew.bat :app:assembleDebug
```

The debug APK is written to `client\unified\android\app\build\outputs\apk\debug\app-debug.apk`. For a release build, provide an HTTPS API URL and production signing configuration; do not ship the emulator URL.

After applying migrations to a fresh PostgreSQL database, create the first operator with `python -m app.cli bootstrap-admin`. This command prompts for credentials without echoing the password and refuses to run once any user exists. Add the network's actual stations (no sample stations are created automatically) with `python -m app.cli create-station --code <CODE> --name <NAME>`.

The last local PostgreSQL verification was `0016_journal_reversals (head)`; current repository migrations advance through 0023. Revisions `0006`–`0008` add scheduled station sessions, recipient pickup QR proof, bag/cage manifest containers, collection-batch linkage, optional parcel handling notes, and private parcel image evidence. Revision `0009_event_context_links` adds authenticated parcel event history and links lifecycle events to their collection batch/session or manifest. Apply pending revisions from this project folder after PostgreSQL is available with `alembic upgrade head` (PowerShell: `.\.venv\Scripts\alembic.exe upgrade head`). They preserve existing parcel and tracking rows. Restart Uvicorn after migration. `MEDIA_STORAGE_DIR` must point to private durable storage in deployed environments; local development defaults to the ignored `data/private-media` directory.

Finance is a config-gated Phase 8 foundation with monthly merchant billing for merchant-paid home delivery and maker-checker expense and driver-payment vouchers. Revisions `eee8d45def7b` and `0011_subscription_billing` add versioned policies/plans, accounts, immutable balanced journal lines, COD collection, cash handover, maker-checker settlements, subscription invoices, and allowance usage. Migration `0012_home_delivery_fee` adds the recipient-paid home-delivery fee record and delivery-completion gate. Revisions `0013`–`0015` bill merchant-paid delivery fees monthly, add maker-checker expense/driver-payment vouchers, and grant finance managers the posting permission needed for approved payouts. `/docs` exposes `/api/v1/finance/*`. Migrations do not seed financial prices. The local development database has configured LYD accounts and plans for the test merchant; these are local records and must be configured separately in other environments. The 10.000 LYD at-door fee and plans were owner-approved through separate maker/checker users. Each additional merchant needs matching merchant-scoped accounts before invoicing or COD settlement. The finance manager creates drafts and a different finance approver activates configurations and plans. Create local role users with `python -m app.cli create-user --email <EMAIL> --full-name <NAME> --role <ROLE> [--station-code <STATION_CODE>]`; the command prompts securely for a password. Migration `0019_warehouse_inventory_read` seeds warehouse employee/manager roles; assigning a station keeps their inventory view station-scoped. Recipient-payer delivery requires the driver to submit `home_delivery_payment_method`; the fee, balanced cash/revenue journal, delivery event, and QR proof commit together. The API shows the amount as dinars; its current integer ledger storage represents LYD at 1,000 subunits per dinar. The Finance workspace provides vouchers, trial-balance totals, and per-account general-ledger reports. Refund policy/payment execution, variance disposition, and external settlement proof remain unfinished. Enterprise remains negotiated and is not an active priced plan. Expense and driver-payment amounts are entered explicitly and do not calculate compensation rules. Do not treat this foundation as production-ready accounting.

The Customer workspace lets an existing contact request an account using the contact's email; a one-time Brevo email verification is required before activation. `POST /api/v1/auth/customer/register` returns a generic result to avoid revealing whether a contact exists; `POST /api/v1/auth/customer/verify` activates the account and grants only `customer.self.read`. `GET /api/v1/customers/me/parcels` returns tracking/status/time for parcels where the linked customer is sender or recipient. Apply migrations through `0023_administration_api` before deployment. Email verification reuses `BREVO_API_KEY`, `PASSWORD_RESET_FROM_EMAIL`, and `PASSWORD_RESET_BASE_URL`. Contacts need a correct email entered by an authorized merchant/operator. Customer parcel booking and booking notifications remain incomplete. Support tickets exist; scheduled escalation and provider-delivered support alerts remain unconfigured.

The Merchant workspace receives the signed-in user's assigned merchant IDs from `/api/v1/auth/me`; staff select an assigned merchant instead of typing its UUID into each form. `/api/v1/merchants/{merchant_id}/parcels` returns a paginated status/tracking summary and hides customer contact data. Membership is checked server-side, with non-members receiving a not-found response. Merchants can create and list their own customer contacts through `/api/v1/merchants/{merchant_id}/customers`; parcel creation verifies that both contacts belong to that merchant. The single-shipment form selects those contacts and active stations from a merchant-scoped station list. Shipment rows provide a protected QR label preview and print layout. CSV bulk import still uses contact and station IDs.

To smoke-test the authenticated customer and parcel APIs against a running local API, run `python scripts/smoke_test_api.py --origin-station <ORIGIN_UUID> --destination-station <DESTINATION_UUID>`. The script prompts for the platform admin credentials, checks valid and rejected transitions, idempotent replay, and ordered parcel event history, and leaves labeled test records in the local database.

To smoke-test the warehouse API flow, run `python scripts/smoke_test_warehouse.py --origin-station <ORIGIN_UUID> --destination-station <DESTINATION_UUID>`. It tests collection, sorting, dispatch, destination receipt, idempotent replay, manifest-linked parcel history, and missing/extra/damaged variance; it leaves labeled test records in the local database.

To smoke-test the driver API flow, run `python scripts/smoke_test_driver.py --origin-station <ORIGIN_UUID> --destination-station <DESTINATION_UUID>`. It tests QR delivery proof, free-text failure notes, the two-attempt limit, and customer-recorded return authorization. It leaves labeled test records in the local database.

`DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS`, `SUPPORT_OWNER_EMAIL`, `SUPPORT_ESCALATION_EMAIL`, and support coverage settings must be configured for deployment. The development JWT key is not suitable for production. Latest local validation (2026-12-13): 60 backend tests passed on isolated SQLite; sixteen client tests passed; Ruff and the unified web build passed. Hosted CI run `49156362976` on `aae241e` passed all four jobs: PostgreSQL 16 migrations through `0023_administration_api`, zone seed, backend tests, backup-script syntax validation, client tests/audit/build, and both Android debug APK builds. Both Render **test** services deployed `aae241e`; API readiness returned `{"status":"ready"}` and the static client loaded its sign-in screen. Render API startup runs `alembic upgrade head`; an authenticated database revision query was not performed. Local Docker is unavailable. Physical-device validation remains pending. Signed-in password change validates the current password and revokes existing tokens. The Finance workspace provides configuration, invoice, voucher, reversal, and ledger-report workflows. Authenticated mobile role workflows, physical field-device and camera/scanner checks, same-origin protection and hardware-backed offline keys, complete financial reconciliation, performance, backup/restore, and production deployment remain unverified. Refund eligibility/payment policy and variance disposition need approved rules; no prices or financial policies were inferred. Customer parcel booking and full driver/warehouse workflow acceptance remain incomplete. See [user and operations guide](outputs/USER-AND-OPERATIONS-GUIDE.md), [Phase 1 review](outputs/PHASE-1-REVIEW.md), [lifecycle decisions](outputs/PARCEL-LIFECYCLE-REVIEW.md), [driver API notes](outputs/PHASE-4-DRIVER-OPERATIONS.md), [requirements crosswalk](outputs/REQUIREMENTS-CROSSWALK.md), [Phase 10 deployment foundation](outputs/PHASE-10-DEPLOYMENT-FOUNDATION.md), and [Phase 8 finance addendum](outputs/PHASE-8-FINANCE-ADDENDUM.md).
