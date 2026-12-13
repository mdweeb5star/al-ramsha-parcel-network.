# Al-Ramsha Technical Architecture

**Aligned to:** [Complete Software Development Specification](AL-RAMSHA-COMPLETE-SPECIFICATION.md)  
**Repository review:** [Requirements crosswalk](REQUIREMENTS-CROSSWALK.md)

This is the target architecture. Components marked as future are not represented as completed just because related API groundwork exists.

## 1. Repository and development environment

The current checkout contains the FastAPI backend at its root and a Kotlin/Compose driver app retained as a migration reference. The target is one shared client product, not a set of independently built role applications:

```text
al-ramsha/
  backend/                 # FastAPI modular monolith, migrations, tests
  client/
    unified/               # one React/TypeScript responsive PWA client
      src/app/             # authentication, routes, shell, workspace switcher
      src/shared/          # API, design system, locale, errors, sync contracts
      src/features/        # driver, warehouse, merchant, customer,
                           # operations, finance, support, public-tracking
      src/platform/        # browser/PWA and native capability adapters
      android/             # Capacitor host for the same client
  android/driver/          # legacy reference, retired after parity acceptance
  infrastructure/          # Docker, proxy, deployment
  documentation/           # architecture, database, API, operations, manuals
  scripts/
  docker-compose.yml
```

The unified client shares one authentication/session model, design system, locale catalog, API client, and navigation shell. Android and browser/PWA are platform targets of the same product. Public parcel tracking is a privacy-limited browser route in that product. The existing driver APK and source remain intact until the unified driver workspace reaches reviewed feature parity.

The current workspace has the backend at its root and a local Compose PostgreSQL service. Planned additions include the unified client, Redis/workers, Nginx, durable private storage, provider integrations, and separate staging/production configuration. Keep secrets in environment/secret management, never source control.

## 2. Component interaction

```mermaid
flowchart LR
  subgraph Client[Unified Al-Ramsha Application]
    Shell[Shared shell, sign-in, locale, workspace switcher]
    Driver[Driver workspace]
    Warehouse[Warehouse workspace]
    Merchant[Merchant workspace]
    Customer[Customer workspace]
    Admin[Operations, finance and support workspaces]
    Tracking[Public tracking route]
    Platform[Android/PWA platform adapters]
    Shell --> Driver
    Shell --> Warehouse
    Shell --> Merchant
    Shell --> Customer
    Shell --> Admin
    Shell --> Tracking
    Driver --> Platform
    Warehouse --> Platform
  end
  API[FastAPI /api/v1]
  Auth[Authentication, RBAC, tenant and station scope]
  Domain[Logistics and finance services]
  DB[(PostgreSQL)]
  Cache[(Redis, planned)]
  Worker[Background workers, planned]
  Files[Private evidence and label storage]
  Notify[Provider-independent SMS/push/email]
  Maps[Configurable map provider]

  Client --> API
  API --> Auth --> Domain --> DB
  Domain --> Cache
  Worker --> DB
  Worker --> Notify
  Domain --> Files
  Platform --> Maps
```

The shell only exposes workspaces granted by the authenticated identity; the server rechecks authorization and tenant/station scope for every request. The public tracking route uses a deliberately limited API contract without personal information. The server is authoritative for parcel transitions, subscription usage, COD, settlements, and ledger state. External providers sit behind adapters so they can be changed without rewriting domain logic.

## 3. Target PostgreSQL data model

UUID identifiers, UTC timestamps, explicit foreign keys, uniqueness constraints, and audit events are the defaults. Financial amounts use integer minor units plus an explicit currency; rates/prices are effective-dated configuration and never embedded as commercial defaults.

```mermaid
erDiagram
  USERS }o--o{ ROLES : user_roles
  ROLES }o--o{ PERMISSIONS : role_permissions
  USERS ||--o| DRIVERS : profile
  DRIVERS }o--o{ VEHICLES : assignments
  CITIES ||--o{ ZONES : contains
  ZONES ||--o{ MOBILE_STATIONS : hosts
  MOBILE_STATIONS ||--o{ STATION_SCHEDULES : schedules
  USERS ||--o{ MERCHANT_USERS : belongs
  MERCHANTS ||--o{ MERCHANT_USERS : access
  MERCHANTS ||--o{ SUBSCRIPTIONS : subscribes
  SUBSCRIPTION_PLANS ||--o{ SUBSCRIPTIONS : plan_versions
  MERCHANTS ||--o{ PARCELS : books
  CUSTOMERS ||--o{ PARCELS : sender_or_recipient
  PARCELS ||--o{ PARCEL_ITEMS : contains
  PARCELS ||--o{ PARCEL_MEDIA : evidence
  PARCELS ||--o{ TRACKING_EVENTS : history
  COLLECTION_BATCHES o|--o{ TRACKING_EVENTS : collection_context
  MOBILE_STATION_SESSIONS o|--o{ TRACKING_EVENTS : session_context
  MANIFESTS o|--o{ TRACKING_EVENTS : transfer_context
  PARCELS ||--o{ PARCEL_EXCEPTIONS : exceptions
  DRIVERS ||--o{ COLLECTION_SESSIONS : operates
  MOBILE_STATIONS ||--o{ COLLECTION_SESSIONS : location
  PARCELS }o--o{ COLLECTION_SESSIONS : collected_in
  WAREHOUSES ||--o{ MANIFESTS : handles
  MANIFESTS ||--o{ MANIFEST_ITEMS : lists
  PARCELS ||--o{ MANIFEST_ITEMS : moves
  DRIVERS ||--o{ ROUTE_ASSIGNMENTS : assigned
  PARCELS ||--o{ COD_TRANSACTIONS : cod
  COD_TRANSACTIONS ||--o{ SETTLEMENT_ITEMS : settles
  SETTLEMENTS ||--o{ SETTLEMENT_ITEMS : includes
  LEDGER_ACCOUNTS ||--o{ LEDGER_ENTRIES : posts
  USERS ||--o{ AUDIT_LOGS : acts
```

The specification's full table inventory remains authoritative. The current schema covers identity/network records, customers/parcels/events, parcel media metadata, scheduled station sessions, collection batches, warehouse scans/manifests/containers/variances, delivery runs/attempts, return authorizations, versioned finance configurations/plans, accounts and immutable journal lines, exact journal-reversal requests, COD, cash handovers, subscriptions, invoices, usage, vouchers, and merchant settlement records. Parcel evidence files are private and stored outside the public web root. Refund eligibility/payment policy, variance disposition, fee assessment, broader audit coverage, and additional reports remain open without deleting historical tracking/financial records.

## 4. FastAPI module boundaries

Target modules under `backend/app/`:

```text
api/v1/       auth, users, merchants, customers, subscriptions, parcels, tracking,
              stations, sessions, drivers, vehicles, routes, warehouse, manifests,
              sorting, dispatches, cod, settlements, invoices, payments, reports,
              notifications, support, admin
core/         settings, security, locale, errors, logging
permissions/  permission catalog and authorization policies
models/       SQLAlchemy entities
schemas/      Pydantic request and response contracts
repositories/ persistence queries and tenant/station scoped reads
services/     transactions and domain rules
workers/      scheduled billing/renewals and notification delivery
```

Routers validate inputs and permissions; services enforce invariants in database transactions; repositories constrain tenant/resource scope; SQL constraints provide a final integrity boundary. Sensitive writes use idempotency keys and append-only audit/tracking events.

## 5. API contract targets

All routes are versioned under `/api/v1`. Core groups are `/auth`, `/users`, `/merchants`, `/customers`, `/subscriptions`, `/plans`, `/parcels`, `/tracking`, `/stations`, `/station-schedules`, `/collection-sessions`, `/distribution-sessions`, `/drivers`, `/vehicles`, `/routes`, `/warehouse`, `/manifests`, `/sorting`, `/dispatches`, `/cod`, `/settlements`, `/invoices`, `/payments`, `/reports`, `/notifications`, `/support`, and `/admin`.

Implemented route slices are documented by generated OpenAPI. `GET /api/v1/parcels/{parcel_id}/events` provides an authenticated, station/merchant-scoped, paginated lifecycle history. Collection events link to collection batch and station session IDs; manifest dispatch and receipt events link to their manifest. Target contract requirements include authentication and authorization, validation, pagination/filtering, stable error responses, rate limiting, idempotency for sensitive transactions, and audit logging. Parcel evidence upload/download requires RBAC plus merchant/station scoping. Mobile clients cannot authorize state transitions or calculate final balances.

`GET /api/v1/auth/me` returns identity, role keys, and role-derived workspace keys for the unified client shell. The current mapping is centralized in `app/core/workspaces.py`; workspace keys only control navigation, while existing API permission dependencies remain authoritative.

Driver intake routes currently include `GET /api/v1/drivers/me/intake-stations` (active destination stations; requires an active assigned driver shift) and `POST /api/v1/drivers/me/parcels` (sender/recipient, optional supplied tracking number, item list, dimensions and special-handling notes). Parcel origin comes from the authenticated driver assignment. Parcel, label and registration event are persisted together, and `client_event_id` provides replay protection. The endpoint intentionally accepts no prices or COD values. Intake is online-only; private photo attachment and offline-safe reconciliation remain open. Both driver and merchant workspaces can render and print the existing QR label payload.

## 6. Roles and access boundaries

| Role | Main access |
|---|---|
| Administrator | Network configuration and all audited operations |
| Operations manager | Stations, schedules, routes, assignments, operational exceptions |
| Driver | Assigned sessions/runs only; minimal sender/recipient data needed for service |
| Warehouse employee | Warehouse scans, sorting, manifests and handovers for authorized facilities |
| Merchant | Own shipments, subscription, invoices, COD statements and support |
| Individual customer | Own bookings, tracking, verification and support |
| Finance staff | COD reconciliation, settlements, invoices, expenses and approved corrections |
| Customer support | Scoped tracking and support tasks; no financial posting |

Every request checks permission plus merchant/resource/station ownership. Roles are not a substitute for tenant scoping. Driver location is limited to approved on-duty operations with disclosure and retention controls. A merchant cannot read another merchant's records; public tracking never exposes personal details.

## 7. Parcel lifecycle and session workflow

The owner-supplied recommended status list is `BOOKED`, `COLLECTED`, `AT_ORIGIN_WAREHOUSE`, `WAREHOUSE_RECEIVED`, `SORTED`, `DISPATCHED`, `AT_DESTINATION_STATION`, `READY_FOR_COLLECTION`, `OUT_FOR_DELIVERY`, `DELIVERED`, `COLLECTED_BY_RECIPIENT`, `DELIVERY_ATTEMPTED`, `COLLECTION_EXPIRED`, `RETURN_REQUESTED`, `RETURN_IN_TRANSIT`, `RETURNED_TO_SENDER`, `CANCELLED`, `LOST`, `DAMAGED`, and `ON_HOLD`.

The backend validates transitions and records previous/current state, actor, UTC time, location, related session/manifest, notes, and evidence references. The current lowercase status set differs; map and migrate it only after reviewing [the requirements crosswalk](REQUIREMENTS-CROSSWALK.md).

Collection sessions bind a driver, vehicle, station, schedule window, expected capacity, parcel scans and a closing manifest. Warehouse receiving reconciles expected/actual/missing/extra/damaged parcels. Sorting assigns city/zone and bag/cage; dispatch scans every item and validates the assigned driver/station/zone. Destination station receipt starts customer collection or optional home-delivery flow. Every handover is transactional and auditable.

## 8. Subscription, COD, and financial ledger design

Subscription plans, allowances, overage, zones, service charges, COD fee, home delivery, returns, oversized, express, validity, grace period, renewals, and merchant-specific rates are administrator-managed versioned configuration. No commercial numbers are approved in the supplied spec; do not seed fictional rates or allowances.

Keep separate financial accounts for Al-Ramsha operating revenue, merchant COD liabilities, merchant subscriptions/invoices, driver pay, operating expenses, refunds, and adjustments. COD collected for a merchant is a payable liability, never Al-Ramsha revenue. Use double-entry postings (or equivalent auditable immutable ledger), integer minor amounts, explicit currency, idempotency, handover/reconciliation, settlement approval, and reversal/adjustment corrections. A settlement cannot be marked paid by an offline client without server confirmation.

The initial Phase 8 API slice uses `/api/v1/finance/configurations`, `/accounts`, `/journals`, `/cod`, `/cash-handovers`, `/settlements`, `/plans`, `/subscriptions`, and `/invoices`. Settings and plans are versioned drafts, activated by a different finance approver; the API rejects missing account mappings. Journal postings require same-currency active accounts and equal debit/credit totals. COD collection debits a configured cash asset and credits the merchant's `MERCHANT_COD_PAYABLE` account. A cash handover stores submitted and received counts; mismatches are marked `variance` and cannot settle. Settlements include only reconciled merchant COD, require separate approval, and are paid with a server-posted journal plus payment reference. Prices, currency, plan fee, allowance, and other commercial values have no seeded values. Plan `rules` are persisted configuration only; full rate evaluation and additional charge posting are not implemented. This is a guarded foundation, not production-ready accounting until variance resolution, all finance workflows, financial acceptance testing, and external reconciliation are completed.

## 9. Arabic and English

Store canonical language-neutral status and permission codes. Web and Android clients ship complete `ar` and `en` message catalogs, with Arabic RTL and English LTR layout, suitable Arabic fonts, translated errors/notifications/invoices/labels, locale-aware number/date formatting, and preserved original names/addresses. APIs accept locale preference for localized customer-facing content while internal values remain canonical.

## 10. Offline synchronization

The unified React/Capacitor client stores supported offline commands and reference data in IndexedDB, encrypted with AES-GCM and per-user non-extractable WebCrypto keys. Only the owner index and record ID are clear; version 3 plaintext queues migrate atomically to encrypted stores. Same-origin script compromise can still access the key and decrypted records, so hardware-backed key storage and physical-device validation remain production requirements. Each command carries a stable client event ID, user, capture time, and expected entity version. Push is at-least-once/idempotent; lifecycle conflicts are returned for review rather than resolved with last-write-wins. Apps show connection, pending count, failure and last sync. Financial settlement remains server-confirmed.

## 11. Security, backups, and deployment

Use secure password hashing, short-lived access and reviewed refresh/session revocation, least privilege, TLS, managed secrets, strict uploads, scoped PII, rate-limited authentication, audit logs, input bounds, and provider-independent integrations. Keep customer evidence and photos in restricted storage. Development uses configurable `MEDIA_STORAGE_DIR`; production must mount a private durable volume and back up media together with its database metadata. Build separate development/staging/production configurations; run migrations as controlled release steps. Production adds HTTPS proxy, private PostgreSQL, worker queues, monitoring/error reporting, structured logs, encrypted automated backups, restore drills, and documented RPO/RTO. Values and hosting/provider selections remain open.

## 12. Delivery backlog with acceptance gates

The complete specification's phase order remains authoritative, with role-specific applications replaced by workspaces in the single unified client:

1. **Foundation:** clean migrations, authentication, RBAC, API docs and tests; add missing sessions/rate limit/error/production-container hardening.
2. **Core logistics backend:** merchants/customers, drivers/vehicles, cities/zones, mobile stations/schedules, complete parcel/tracking, collection sessions, warehouse receipt/sorting/manifests/dispatch. Acceptance includes full traceable lifecycle and rejected unauthorized transitions.
3. **Unified shell and driver workspace:** responsive React/TypeScript PWA, Capacitor Android target, authentication/workspace routing, migrate driver workflows and offline sync. Keep the native driver reference until parity is accepted.
4. **Warehouse workspace:** receive/reconcile/sort/bag/cage/dispatch/exception flows in the same app; wrong-zone dispatch blocked or authorized override audited.
5. **Merchant workspace:** plans/allowance, shipments/bulk labels/tracking/invoices/COD reports; enforce tenant and plan limits.
6. **Customer workspace and public tracking route:** booking, tracking, notifications, station windows, OTP/QR; public route omits PII.
7. **Operations, administration, finance, and support workspaces:** network operations, user/merchant/warehouse management, audited reports and permission-scoped workflows in the same app.
8. **Finance/COD:** liability accounting, handover reconciliation, settlements, driver pay/expenses, refunds; reconcile test cases and prevent duplicate collection/settlement.
9. **Integration:** security, all-workspace permissions, Android/browser device, offline, financial, locale, performance and restore tests.
10. **Production:** deployment, HTTPS, backups, monitoring, one signed Android app and one browser/PWA deployment, manuals; no release claim without real-device and deployment verification.

Phase completion requires the listed acceptance criteria and actual test evidence; a backend smoke check does not complete a workspace or client-platform phase.
