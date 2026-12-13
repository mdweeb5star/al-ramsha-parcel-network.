# Al-Ramsha Requirements Crosswalk

**Reviewed:** 2026-12-07  
**Canonical source:** [Complete Software Development Specification](AL-RAMSHA-COMPLETE-SPECIFICATION.md)

The complete specification supplied by the owner supersedes the initial baseline and its phase numbering. This document maps the current repository to that specification; code that predates it is retained as early backend groundwork, not evidence that a new-spec phase is complete.

## Current implementation inventory

- FastAPI, PostgreSQL, SQLAlchemy, Alembic, JWT authentication, RBAC, and OpenAPI.
- Customer and parcel registration, a parcel event log, and a provisional parcel state graph.
- Collection batches, local warehouse receipt, sorting scans, dispatch manifests, destination scans, and missing/extra/damaged variance records.
- Delivery run assignment, recipient run detail including special-handling notes, delivery attempts, QR evidence digest, failure categories/notes, a two-attempt cap, and staff-recorded customer return authorization.
- A first-admin bootstrap and local smoke-test scripts.
- Versioned finance configuration/plans, chart-of-accounts, immutable double-entry journals, COD expected/collection, cash handovers, subscriptions/invoices/allowance use, maker-checker settlements, recipient payment receipts, merchant home-delivery charges on monthly invoices, and maker-checker expense/driver-payment vouchers.
- The previously verified local PostgreSQL database was at `0016_journal_reversals`; repository migrations now extend to `0019_warehouse_inventory_read`. Local application of 0019 is pending because Docker Desktop's PostgreSQL engine is currently stopped; the Render test API startup successfully applied 0019 and passed its readiness health check. The API readiness endpoint returned `{"status":"ready"}` in the earlier local check.

The latest backend test run reported **42 passed** on isolated SQLite. The prior complete disposable PostgreSQL 17 run reported **37 passed** at migration `0016_journal_reversals`; it has not yet been repeated against migration 0019. The PostgreSQL run found and fixed foreign-key ordering defects in delivery fee posting and monthly invoicing. Tests include recipient and merchant fee workflows, monthly invoicing/payment, COD settlement approval/payment and balanced ledger, maker-checker voucher approval and posting, reversals, production configuration validation, station inventory scope/filtering, and workspace grants. This increment also passed all 6 client outbox tests, Ruff, and the unified client production build. Earlier checks reported zero npm audit findings, database-only backup/restore passing, and emulator language/layout checks. A local API latency baseline is recorded, not an SLO. Hosted CI has not yet run. Full end-to-end acceptance still depends on incomplete Phase 3–8 workflows, driver offline operations, physical-device testing, and external/production-like validation. See [Phase 9 test report](PHASE-9-TEST-REPORT.md).

## Unified application architecture decision

The owner has replaced separate role-specific apps/portals with one role-based client product. The shared shell will have Android and browser/PWA targets from one React/TypeScript client codebase. Public tracking is a privacy-limited route inside the browser target. Current `android/driver/` code is retained as a migration reference, not treated as the unified app. See [Unified Application Architecture](UNIFIED-APPLICATION-ARCHITECTURE.md).

## Phase mapping to the supplied specification

| Spec phase | Status | Existing work and remaining scope |
|---|---|---|
| 1 — Project Foundation | **Core complete; hardening gaps remain** | Backend project, PostgreSQL migrations, authentication, RBAC, OpenAPI, and tests exist. Still missing refresh/session/device management, login rate limiting, a password-change endpoint, stable standard error envelope, production API container/deployment, and broader audit coverage. |
| 2 — Core Logistics Backend | **Core acceptance met; owner review recommended** | Service cities/zones, mobile stations and schedules, merchants and membership, drivers/vehicles, parcel registration/items/labels, collection/distribution sessions, warehouse receipt/sorting/manifests, route containers, private evidence, delivery APIs, and recipient QR pickup are implemented. Owner-provided Tripoli city and T01–T08 zones are now seeded in the local database and in the production migration job. Lifecycle events have paginated authenticated reads and nullable links to batch/session/manifest. PostgreSQL is at revision 0016. Open product decisions include station locations/schedules, evidence retention, customer verification for return authorization, and any station-to-home-delivery linkage. See [Phase 2 review](PHASE-2-REVIEW.md). |
| 3 — Unified shell and driver workspace | **Online delivery and station workflows added; parity remains** | React/TypeScript shell, login, locale switch, and server-authorized workspaces are implemented. The driver workspace lists the signed-in driver's assigned runs, displays recipient and parcel delivery details, and submits QR-proven delivery or documented failure attempts; recipient-payer deliveries require a payment method and the backend applies the two-attempt limit. Drivers can start/end shifts, register parcels from an active shift with generated labels, open schedule- and date-validated mobile-station collection/distribution sessions, scan collected/arriving parcels, and record recipient pickup QR scans. Driver parcel registration creates no merchant association, COD, or delivery charge. These flows are online-only; camera/scanner integration, offline driver outbox, signed release, and field-device verification remain. |
| 4 — Warehouse workspace | **Initial workflows plus manifest reconciliation, station inventory, and offline receipt queue** | Unified screen calls receive, sort, manifest, and read-only station inventory APIs. Inventory is station-scoped for assigned staff, paginated/filterable, ordered by configured destination zone, and excludes parcels not physically held at a station; it omits customer contact details. Local receipt/sort scans and receipt scans for an already loaded, dispatched manifest can be saved in per-user IndexedDB and replayed in order with the same event ID. Manifest receipt versions advance with queued scans; a manifest conflict blocks later receipt scans for that manifest and sends them to review. Manifest reconciliation shows expected, received, missing, extra, and damaged parcels; supports destination receipt scans and closing receipt to record missing parcels. Offline manifest creation, dispatch, and close remain unavailable, as do scan-device integration, exception disposition, and protected/encrypted offline storage. |
| 5 — Merchant workspace | **Initial shipment form built; APIs partial** | Shipment registration uses existing contracts. Versioned plans, subscriptions, invoice APIs, and allowance usage now exist. Bulk upload, merchant-scoped self-service, label/report UI, and actual rate quoting remain open. |
| 6 — Customer workspace and public tracking route | **Privacy-limited tracking built** | Public lookup returns current status and timestamps only. Customer accounts, booking, verification, notifications, and support requests remain open. |
| 7 — Operations, administration, finance, and support workspaces | **Initial screens built** | Operations resource lists and permission-checked support parcel lookup exist in the unified client. Full admin CRUD, reporting, user/role management, and support ticket workflows remain open. |
| 8 — Finance and COD Reconciliation | **Expanded workflows; still not production-ready** | Versioned plans, monthly invoices/usage, balanced journals, COD, handovers, and settlements exist. Recipient pays 10.000 LYD at the door with atomic delivery posting; merchant-payer fees go on the monthly subscription invoice. Expense and driver-pay vouchers require explicit amounts/accounts and independent approval. The local development database has active owner-supplied Starter, Growth, and Business plans; migrations do not seed commercial prices, and Enterprise remains negotiated. Merchant `TEST-77` has merchant-scoped subscription receivable and COD payable accounts, a Starter subscription through 2027-02-28, and an issued but unpaid February 2027 invoice for 200.000 LYD. A read-only trial balance reports journal totals by account/currency. Refund/reversal policy, COD/handover/settlement variance resolution, financial reports, and external settlement reconciliation remain open. |
| 9 — Integration and Testing | **Local validation passing for current increment; full acceptance pending unfinished workflows** | 42 backend tests pass on isolated SQLite; the last disposable PostgreSQL 17 run had 37 passing tests at migration `0016_journal_reversals`, before the inventory endpoint and migration 0019. Six IndexedDB queue tests pass. Ruff and unified client production build pass. The APK was installed and English LTR/Arabic RTL sign-in screens were visually checked on the connected emulator. Earlier, a disposable PostgreSQL database backup restored into an empty database at migration head `0016_journal_reversals`. A local readiness-endpoint latency baseline is recorded without claiming an SLO. CI now runs client tests/audit, PostgreSQL 16 migrations/tests, web build, and Android assembly; hosted CI has not run. The unified online delivery and station-session UI still needs end-to-end device acceptance. Spec-level acceptance remains pending incomplete Phase 3–8 workflows, driver offline capability, physical-device/scanner checks, and production-like security, performance, finance, and media-recovery validation. See [Phase 9 test report](PHASE-9-TEST-REPORT.md). |
| 10 — Production Deployment | **Provider-neutral container scaffold created; deployment incomplete** | Backend/web images, internal PostgreSQL and media volumes, migration dependency, health checks, and Caddy HTTPS proxy are defined. Production settings require an accountable `SUPPORT_OWNER_EMAIL`. Image builds, Compose startup, fresh migration, API health, and local HTTPS routing were verified with throwaway credentials. No real host/domain, public DNS/TLS, monitoring, automated backups/restore, signed mobile releases, manuals, or training materials. |

## Status terminology reconciliation

The supplied specification’s recommended states include `BOOKED`, `AT_ORIGIN_WAREHOUSE`, `WAREHOUSE_RECEIVED`, `DISPATCHED`, `READY_FOR_COLLECTION`, `COLLECTED_BY_RECIPIENT`, `DELIVERY_ATTEMPTED`, and other exception states. The current database/API uses a different provisional set such as `registered`, `at_origin_station`, `sorted`, `in_transit`, and `at_destination_station`.

The persisted-to-spec status mapping is documented in [Parcel Lifecycle Review](PARCEL-LIFECYCLE-REVIEW.md) and covered by compatibility tests. Do not rename persisted states in place without a reviewed data migration. The specification-only statuses and their transition rules remain deferred until operations are approved.

## Owner decisions captured

- Delivery proof: QR scan. The driver API stores a digest of the scanned QR value as evidence; it does not verify a customer-issued signature/token.
- Driver failure: “not available to receive” or “other”; driver notes are required.
- Delivery attempts: maximum two per parcel.
- Home delivery price: flat 10.000 LYD; payer may be merchant or recipient. Recipient payer is collected at the door; merchant payer is billed on the monthly subscription invoice. An invoice containing the LYD fee requires an LYD merchant plan for that period.
- Support owner: manager at `mdweeb5star@gmail.com`; coverage 09:00–19:00 Africa/Tripoli. Urgent incidents escalate immediately to the platform administrator at that address; standard unresolved cases escalate after one coverage hour. The policy is shown in the support workspace and served by `/api/v1/public/support-contact`.
- Return authorization: customer. Current workflow records a sender/recipient customer and the staff user who entered it. It cannot authenticate the customer because no customer login, OTP, or signature method was selected.

## Tripoli service-zone master data

The owner supplied these eight active zones under city code `TRIPOLI`. They are stored in the local database, and the production migration job applies the same idempotent seed after Alembic migrations.

| Code | Arabic name | English name |
|---|---|---|
| T01 | وسط طرابلس | Central Tripoli |
| T02 | سوق الجمعة | Souq Al-Jumaa |
| T03 | تاجوراء | Tajoura |
| T04 | عين زارة | Ain Zara |
| T05 | أبو سليم | Abu Salim |
| T06 | قرقارش | Gargaresh |
| T07 | جنزور | Janzour |
| T08 | السراج | Al-Sarraj |

The seed script is [seed_tripoli_network.py](../scripts/seed_tripoli_network.py). It refuses to silently overwrite a conflicting existing name.

Recipient pickup at a mobile station uses the owner's selected QR method as a one-time bearer token. It proves possession of the QR value, not independent identity; customer account authentication and QR delivery remain future client responsibilities.

## Missing external/product decisions

- Overage rules, merchant-specific rates, COD fees, return/oversize/express charges, taxes, supported currencies, settlement frequency, driver pay, commissions, and expense policy. Store approved values as versioned configuration; do not create defaults that imply commercial policy. The owner has specified the home-delivery fee as 10.000 LYD and supplied monthly plans: Starter 200 LYD/50 parcels, Growth 300 LYD/110, Business 600 LYD/250; Enterprise is negotiated. These plans are active in the local development database only.
- Tripoli zone names/codes T01–T08 are now supplied and configured. Remaining network data includes mobile station locations and coordinates, schedules, windows, capacities, routing/assignment rules, vehicle requirements, and operating calendar.
- SMS/push/email providers and credentials; OTP provider and expiry/attempt policy; map provider and licensing/coverage; file/photo storage provider; payment methods/provider.
- Customer identity/authorization method, parcel/customer data retention, privacy jurisdiction, location tracking consent/retention, and evidence/photo retention.
- Measurable availability, performance/load targets, backup retention, RPO/RTO, hosting region/provider, and an after-hours on-call method beyond email escalation.
- Whether one physical parcel booking may contain multiple parcel items; required dimensions/weight/special handling; oversized definitions; lost/damaged custody and claim rules; collection expiry; customer refusal and return cutoff.

## Repository and engineering notes

- This workspace has no Git metadata, so change history/branch review is unavailable.
- Current repository is an API-focused project, not yet the monorepo in section 16 of the complete specification. Expand incrementally into `backend/`, `android/`, `web/`, `infrastructure/`, and `documentation/` when the owner authorizes those application tracks; avoid a disruptive move during the current backend slice.
- Current driver operations were implemented before the complete specification was supplied. Treat them as backend groundwork. The owner has since changed the client architecture: Phases 3–7 now deliver role workspaces inside one shared application; the current native driver app remains a migration reference.

## Recommended next implementation order

1. Complete Phase 8 variance handling, authorized refund policy, expense evidence/categories, and reports; create a merchant-specific receivable account and subscription for each onboarded merchant before issuing its invoice.
2. Complete unified client workflows and device verification; extend offline synchronization to field/driver workflows after defining safe replay semantics.
3. Finish the missing Phase 3–8 workflows, then repeat Phase 9 full lifecycle, field-device, external security, production-scale performance, financial source-reconciliation, and media/encrypted backup-restore acceptance.
4. Close Phase 10 after the accountable support owner and hosting/domain, secrets, backup retention, RPO/RTO, monitoring, and mobile release decisions are provided; then deploy and verify production.

## Phase 2 network slice added in the current implementation

- Endpoints: `GET/POST /api/v1/service-cities`; `GET/POST /api/v1/service-cities/{city_id}/zones`; `GET/POST /api/v1/mobile-stations`; `GET/POST /api/v1/mobile-stations/{station_id}/schedules`; `GET/POST /api/v1/merchants`; `POST /api/v1/merchants/{merchant_id}/users`; `GET/POST /api/v1/drivers`; `GET/POST /api/v1/vehicles`; `POST /api/v1/drivers/{driver_id}/vehicles`; `GET /api/v1/parcels/{parcel_id}/label`.
- Parcel registration accepts optional merchant and destination-zone IDs, item descriptions/quantities, dimensions in integer millimetres and grams, special-handling notes, and generates an opaque tracking code if omitted. Label payload currently contains the tracking code only; it carries no customer personal data.
- Permission keys added by migration: `network.read`, `network.manage`, `schedule.manage`, `merchant.manage`, `fleet.manage`. Existing platform administrators receive these grants through the migration. Merchant membership gates access to that merchant's parcels.
- No subscription price, allowance, COD fee, delivery charge, or other financial rule is created by this slice.
- Additional operations: `POST /api/v1/station-sessions`; `GET /api/v1/station-sessions/{session_id}`; `POST /api/v1/station-sessions/{session_id}/scans`; `POST /api/v1/station-sessions/{session_id}/pickup-scans`; `POST /api/v1/station-sessions/{session_id}/close`; `POST /api/v1/parcels/{parcel_id}/pickup-qr`; `POST/GET /api/v1/parcels/{parcel_id}/media`; `GET /api/v1/parcels/{parcel_id}/media/{media_id}/content`; `POST /api/v1/warehouse/containers`; `GET /api/v1/warehouse/containers/{container_id}`; `POST /api/v1/warehouse/containers/{container_id}/parcels`; `POST /api/v1/warehouse/containers/{container_id}/seal`; `POST /api/v1/warehouse/manifests/{manifest_id}/containers/{container_id}`.
- `GET /api/v1/warehouse/inventory` returns paginated station-held parcels. Optional filters are `station_id`, `destination_zone_id`, `status`, `tracking_number`, `offset`, and `limit`. It requires `warehouse.inventory.read`; assigned users are restricted to their station, and unassigned users must also have explicit `warehouse.inventory.network.read` to query network-wide inventory. Migration 0019 seeds station-scoped warehouse employee/manager roles and grants network-wide inventory only to `platform_admin`. The response includes status totals and configured destination-zone names in Arabic and English, and excludes customer contact information. Only `at_origin_station`, `sorted`, `at_destination_station`, and `ready_for_collection` represent station inventory.
- Station session creation checks active schedule, requested service date weekday and effective date. Session scans record an idempotency event and transition collection parcels to `collected` or destination parcels to `ready_for_collection`. Schedule times are exposed for planning; server does not invent a timezone-specific lockout policy.
- A bag/cage accepts sorted parcels for its exact route. It must be non-empty and sealed before manifest attachment. Dispatch and receipt update container status with timestamps; the manifest scan reconciliation remains the handover record.
- Recipient pickup uses an unguessable, one-time QR token: only its SHA-256 digest is stored, consuming it records the operator/session/event and transitions to `collected_by_recipient`, and only the same event can be replayed idempotently. Re-issuing an unused QR invalidates the prior token. Expiry is not set because the customer collection expiry policy has not been decided. This bearer QR proves possession, not independent identity; merchant/user delivery of the QR to the recipient remains a client responsibility.
- Parcel photos/evidence accept JPEG, PNG, or WebP up to configurable `MEDIA_MAX_BYTES` (default 10 MiB). Files use random server-generated keys, are not served from public static paths, and downloads require parcel-read authorization plus tenant/station scope. `MEDIA_STORAGE_DIR` defaults to a private local development directory; production must mount private durable storage and include it in backups. Automatic deletion is disabled until an evidence retention policy is decided. `parcel.media.upload` is granted to platform admins by M8; operational roles need an explicit permission grant.
- Parcel responses preserve the lowercase database/API `status` and add `canonical_status`: `registered`→`BOOKED`, `collected`→`COLLECTED`, `at_origin_station`→`WAREHOUSE_RECEIVED`, `sorted`→`SORTED`, `in_transit`→`DISPATCHED`, destination/ready/delivery statuses map to their uppercase spec names, and return/cancel states keep their matching names. This is an API compatibility view, not a destructive database rewrite. `COLLECTED_BY_RECIPIENT` is now included after QR confirmation.
- PostgreSQL is confirmed at `0009_event_context_links (head)`. The automated suite reports 20 passing tests and Ruff passes. Tests use isolated SQLite; a live `/api/v1/health/ready` request returned HTTP 200.
- `GET /api/v1/parcels/{parcel_id}/events` returns paginated lifecycle history to authorized parcel readers. Each transition event records actor, status edge, time, station, and optional reason; collection events link to their batch/session and transfer events link to their manifest. Media records can reference an event.
