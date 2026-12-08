# Al-Ramsha Parcel Network — Master Specification (Initial Baseline)

> **Superseded:** The owner supplied a complete product specification on 2026-12-05. Use [AL-RAMSHA-COMPLETE-SPECIFICATION.md](AL-RAMSHA-COMPLETE-SPECIFICATION.md) as the canonical source and [REQUIREMENTS-CROSSWALK.md](REQUIREMENTS-CROSSWALK.md) for reconciled implementation status. This file is retained as the earlier technical baseline and historical decisions only.

**Status:** Initial architecture baseline created from the project request. No prior master specification or repository was present in the supplied workspace. This document is the reviewable starting specification; business decisions listed in “Open information” remain unapproved.

## 1. Scope and principles

Build a parcel network platform with a FastAPI backend, PostgreSQL as the source of truth, and later Android applications for drivers and warehouse staff. Deliver the architecture and implementation backlog first. Phase 1 is limited to repository foundation, database connectivity and migrations, authentication, role-based permissions, API documentation, and automated tests. Do not start Android work or Phase 2 until Phase 1 is reviewed.

Principles: preserve an auditable parcel and financial history; scope operational access to a station; make localization and business rules configurable; support safe retry and offline synchronization; store money as integer minor units with an explicit currency; use UTC timestamps and localized presentation; never invent prices, subscription rates, COD fees, or settlement rules.

## 2. Repository and environment

Initial proposed layout:

```text
al-ramsha/
  app/                         # FastAPI source (Phase 1)
    api/v1/                    # routers and dependencies
    core/                      # config, security, permissions
    db/                        # engine, session, base
    models/ schemas/ services/
  alembic/versions/            # ordered DB migrations
  tests/                       # unit and API integration tests
  docs/                        # architecture and operations
  pyproject.toml               # pinned/runtime and dev dependencies
  alembic.ini .env.example Dockerfile compose.yaml
```

Use a supported Python release selected in CI, pinned dependencies, PostgreSQL, Alembic, pytest, and Ruff. Local development uses environment variables or an ignored `.env`; secrets must never be committed. Docker Compose is the reproducible local PostgreSQL environment. The actual machine currently exposes no usable Python interpreter (`python.exe` resolves to the Windows app alias) and no Git executable; this is recorded as a verification constraint, not a product requirement.

## 3. System architecture and interactions

```mermaid
flowchart LR
  Admin[Admin web client, future] -->|HTTPS REST / JSON| API[FastAPI API]
  Driver[Driver Android app, Phase 2+] -->|HTTPS + idempotent sync| API
  Warehouse[Warehouse Android app, Phase 2+] -->|HTTPS + idempotent sync| API
  API --> Auth[JWT auth + RBAC + station scope]
  API --> Services[Domain services]
  Services --> DB[(PostgreSQL)]
  Services --> Outbox[(Transactional outbox, later)]
  API --> OpenAPI[OpenAPI / Swagger UI]
  Backup[Encrypted backup job] --> DB
```

Clients call versioned REST APIs. Routers authenticate and authorize; services enforce domain invariants inside transactions; repositories/models persist state; PostgreSQL constraints reinforce uniqueness and integrity. Future integrations and notifications consume an outbox so external side effects do not escape a failed transaction. Mobile clients retain pending commands locally and reconcile against server versions; the server remains authoritative for financial and parcel state.

## 4. PostgreSQL data model and ERD

Core entities: `stations`, `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `customers`, `parcels`, `parcel_events`, `collection_batches`, `distribution_runs`, `warehouse_scans`, `subscriptions`, `cod_transactions`, `ledger_accounts`, `ledger_entries`, `idempotency_records`, `sync_cursors`, `audit_events`, `system_settings`.

```mermaid
erDiagram
  STATIONS ||--o{ USERS : scopes
  USERS }o--o{ ROLES : user_roles
  ROLES }o--o{ PERMISSIONS : role_permissions
  STATIONS ||--o{ PARCELS : handles
  CUSTOMERS ||--o{ PARCELS : sends_or_receives
  PARCELS ||--o{ PARCEL_EVENTS : history
  USERS ||--o{ PARCEL_EVENTS : records
  STATIONS ||--o{ COLLECTION_BATCHES : opens
  USERS ||--o{ COLLECTION_BATCHES : operates
  COLLECTION_BATCHES ||--o{ PARCELS : collects
  STATIONS ||--o{ DISTRIBUTION_RUNS : dispatches
  USERS ||--o{ DISTRIBUTION_RUNS : drives
  DISTRIBUTION_RUNS }o--o{ PARCELS : manifest
  PARCELS ||--o{ COD_TRANSACTIONS : collects
  PARCELS ||--o{ LEDGER_ENTRIES : references
  USERS ||--o{ AUDIT_EVENTS : acts
```

All tables use UUID primary keys, `created_at`/`updated_at` UTC timestamps where applicable, and explicit FK/delete rules. Operational tables carry station ownership where needed. Parcels carry an opaque human-readable tracking number with a unique index, sender/recipient references and address snapshots, current status/version, optional assigned run and configurable money/currency fields. Events are append-only with actor, from/to states, station, device/client event ID, server timestamp, client timestamp and metadata. Ledger entries are immutable balanced debit/credit postings; corrections use reversals. Use `NUMERIC` only for rates/configuration; posted amounts use integer minor units. Unique constraints cover tracking numbers, role/permission pairs, idempotency keys by principal, and client event IDs by device. Index station/status/updated time and event parcel/time. PII retention and deletion policy require a business decision.

## 5. FastAPI backend modules

`app/main.py` creates the application and OpenAPI metadata. `app/api/v1/router.py` aggregates `auth`, `users`, `roles`, `stations`, `parcels`, `warehouse`, `runs`, `subscriptions`, `cod`, `ledger`, and `sync` routers as their phases arrive. `app/core/config.py` validates environment configuration; `security.py` hashes passwords and issues/verifies access tokens; `permissions.py` defines permission keys and guards. `app/db/` owns engine/session/base. `app/models/` maps persistence; `app/schemas/` defines request/response contracts; `app/services/` owns transactions and domain rules. `app/dependencies/` provides current user, permission, and station scope. `app/errors.py` maps domain errors to stable HTTP responses.

## 6. API endpoint specification

All paths are under `/api/v1`; JSON uses snake_case, timestamps are ISO 8601 UTC, UUIDs identify records, and error responses have stable `code`, `message`, and optional `detail`. OpenAPI is available at `/docs`, `/redoc`, and `/openapi.json` in non-production; production exposure is configurable.

| Method and path | Permission | Purpose |
|---|---|---|
| `GET /health/live` | public | Process liveness |
| `GET /health/ready` | public/internal policy | DB readiness |
| `POST /auth/token` | public, rate-limited | OAuth2 password form; access token |
| `GET /auth/me` | authenticated | Current identity, roles, station |
| `POST /auth/password` | authenticated | Change own password |
| `GET /stations` | `station.read` | List allowed stations |
| `GET /users` / `POST /users` | `user.read` / `user.manage` | User administration |
| `GET /roles` / `PUT /roles/{id}/permissions` | `role.read` / `role.manage` | RBAC administration |
| `POST /parcels` / `GET /parcels/{id}` | `parcel.create` / `parcel.read` | Register/query parcel (later phase) |
| `POST /parcels/{id}/transitions` | `parcel.transition` | Validated status command |
| `POST /warehouse/scans` | `warehouse.scan` | Idempotent receive/sort scan |
| `POST /runs` / `POST /runs/{id}/dispatch` | `run.manage` | Prepare/dispatch run |
| `POST /sync/push` / `GET /sync/pull` | `sync.use` | Offline command upload/change feed |
| `GET /ledger/entries` | `ledger.read` | Read-only ledger queries |

The non-Phase-1 routes above are contract targets, not implemented endpoints. Mutating endpoints use `Idempotency-Key` or stable client event IDs. Pagination is cursor-based for feeds; filters are explicit and station-scoped.

## 7. Roles and permission matrix

Permission keys, rather than role-name checks, are enforced. Proposed roles are defaults and require owner review. “Own station” means an assigned station; central roles need explicit global scope.

| Permission family | Platform admin | Network manager | Station manager | Warehouse operator | Driver | Finance officer | Support/read-only |
|---|---:|---:|---:|---:|---:|---:|---:|
| Users/roles/configuration | full | read/manage scoped | manage station users | — | — | — | read limited |
| Parcel create/read/transition | full | scoped | station | station | assigned run only | read | read |
| Warehouse scans/manifests | full | scoped | station | station | assigned handoff | — | read |
| Run assign/dispatch | full | scoped | station | prepare | own run actions | — | read |
| Subscription/COD operations | full | read | station operations | — | record authorized collection only | reconcile | read |
| Ledger/post/reconcile | full | read | — | — | — | post/reconcile | read |
| Audit/report access | full | scoped | station | limited | own actions | finance scope | limited |

No role grants access by itself: each request checks permission plus resource/station ownership. Role grants and privileged actions are audited. Phase 1 seeds roles/permissions from code and supports assigning them to users; final operational assignments await review.

## 8. Parcel lifecycle and transitions

Proposed states: `registered → collected → at_origin_station → sorted → in_transit → at_destination_station → out_for_delivery → delivered`. Exception paths: `delivery_failed → out_for_delivery` (bounded attempts configurable); `delivery_failed → at_destination_station`; `cancelled` before dispatch subject to policy; `return_in_transit → returned_to_sender`. Warehouse receipt/dispatch and driver handoffs append events. No direct status editing. Each transition names actor, station, reason, event ID and expected version; invalid edges, stale versions, and duplicate events are rejected or idempotently acknowledged. Delivery proof and failed-delivery reason requirements, attempt limits, cancellation cutoff, and return rules are open decisions.

## 9. Mobile station collection/distribution workflow

Collection: driver authenticates and downloads assigned route/station reference data; scans or enters parcel identifiers; captures permitted sender, recipient, address and evidence; validates required fields locally; queues a UUID command with device time and sequence; presents pending/synced/conflict state. Server validates authorization, idempotency and parcel uniqueness, commits parcel plus event, and returns canonical state. Station distribution: staff prepare a destination/station batch, scan each parcel against the batch, validate destination and duplicate status, close/count the batch, and record handoff to a run/driver with signatures or evidence as policy requires. Exceptions become explicit reason-coded events, never silent edits.

## 10. Warehouse receiving, sorting and dispatch

Receiving scans an inbound bag/manifest, reconciles expected and actual parcels, records missing/extra/damaged exceptions, then commits receipt events. Sorting assigns destination station or lane from configured routing rules and records each scan. Dispatch creates a manifest/run, verifies station, destination, parcel state and count, seals/records handoff, and emits dispatch events atomically. Destination warehouse receives against the manifest and reports variance. No scan may silently move a parcel between stations. Rules for bagging, labels, route planning, and exception ownership remain open.

## 11. Subscription, COD and financial ledger

Do not hard-code or infer any price, rate, fee, billing cycle, commission, tax, COD remittance deadline, cash limit, or settlement rule. Store versioned effective-dated configuration with currency, explicit units, author, approval and audit history. Subscription plans and customer subscriptions reference immutable plan versions; charges are generated only by an approved rule. COD captures the amount due from the parcel instruction as integer minor units and currency; collection is a separately authorized, idempotent transaction with collector, time, method and evidence. Reconciliation and remittance post balanced immutable ledger entries. Reversals correct mistakes. Ledger accounts are configured and posting enforces same-currency balanced debits/credits within a transaction. Separate parcel value, shipping charge, COD collected and settlement payable. Never use floating point for money. Legal accounting basis, chart of accounts, tax, recognition, liability ownership, cash custody, subscription proration, refunds and settlement policy are open decisions.

## 12. Arabic/English localization

API stores canonical enum codes and locale-neutral values, not translated state strings. Client text uses `ar` and `en` catalogs with a fallback locale and plural/context support. Arabic UI is RTL; layout direction is set at screen root and mirrored only where appropriate (maps/barcodes remain direction-neutral). Accept `Accept-Language`; format dates, numbers and currency in clients with locale and IANA timezone preferences. Persist timestamps in UTC and preserve original user-entered address text plus structured fields when available. Search may use normalized Arabic forms while retaining source text. API validation errors return stable codes and parameters for client translation.

## 13. Offline synchronization

Each device has a device ID, authenticated user, schema version, last acknowledged cursor, and durable local command queue. Commands/events have globally unique client IDs, client sequence/time, entity version and payload. Push is at-least-once with idempotent server processing. Pull is cursor-based with tombstones and server version. Server validates permission and current state, stores accepted commands with domain changes in one transaction, then returns canonical state or a structured conflict/rejection. Conflicts are never silently last-write-wins for lifecycle or money; safe descriptive fields may use a documented merge policy. Device revocation, queue encryption, retention, clock skew, attachment upload, schema upgrades, and conflict UI need security/product review.

## 14. Security, backup and deployment

Use Argon2id password hashing; short-lived signed access tokens and a reviewed refresh/revocation design; TLS in transit; managed secret storage; least privilege for DB/application accounts; station/resource checks; rate limits on login; input bounds; audit events for authentication, grants, lifecycle and money actions; redact credentials and PII from logs. Use parameterized ORM access, restrictive CORS, secure headers, dependency scanning and a security review before production. Backups are encrypted, access controlled, monitored, and restored in scheduled drills; define RPO/RTO and retention before launch. Deploy stateless API containers behind TLS ingress, run Alembic as a controlled release step, use managed PostgreSQL with private networking, health probes, metrics, structured logs, alerting, and staged rollback. Environment-specific secrets and database URLs are not committed. Production topology, region, hosting provider, retention and recovery objectives require owner approval.

## 15. Implementation backlog and acceptance criteria

| Phase | Work | Acceptance criteria |
|---|---|---|
| 0 — Foundation docs | This specification, diagrams, open decisions | Reviewed baseline; all assumptions/open decisions visible; no invented financial rules |
| 1 — API foundation | Packaging, config, FastAPI app, PostgreSQL engine, Alembic initial migration, health endpoints | Fresh DB upgrades cleanly; app starts from documented env; readiness fails clearly if DB unavailable |
| 1 — Identity/RBAC | User/role/permission schema, password hashing, token issue/validation, guards, station scope primitives | Valid login succeeds; invalid credentials fail; disabled user rejected; unauthorized permission denied; station scope covered |
| 1 — API contract | Versioned router, OpenAPI metadata/security schemes, stable error envelope | Docs enumerate implemented endpoints and auth; schema generation succeeds |
| 1 — Automated tests | Unit and API tests against isolated test DB/SQLite where compatible | Auth, password hashing, permission allow/deny, health, migration/model behavior pass; command and results recorded |
| 1 — Review gate | Owner review and resolution of blocking decisions | Phase 1 accepted before any Phase 2 implementation |
| 2 — Customers/parcels | Customer records, tracking, lifecycle service/events | Unique tracking; allowed/denied edges; concurrency/version and audit tests pass |
| 3 — Station/warehouse | Collection batches, receiving, sort scans, manifests, dispatch | Idempotent scans; manifest variance recorded; station boundaries enforced |
| 4 — Driver operations | Routes, handoffs, delivery proof, exception workflow | Offline queue/retry and delivery transitions accepted on target devices |
| 5 — Finance | Configured subscriptions, COD capture, reconciliation, ledger | Owner-approved rules only; balanced postings and reversal controls pass |
| 6 — Offline/localization | Sync feed, conflict handling, Arabic/English catalogs and RTL screens | Repeated delivery is safe; conflicts visible; both locales meet acceptance review |
| 7 — Production readiness | Hardening, backups, restore drill, monitoring, load/security review | Approved RPO/RTO; restore drill passes; operational runbooks and alerts work |

The user authorized progression through Phase 4. Phase 2 customer/parcel endpoints, Phase 3 collection/warehouse workflow, and Phase 4 driver workflow are implemented in code. The latest PostgreSQL migration required by the current code is `0004_driver_operations`; local API validation should be rerun after applying it and restarting the API. Offline command replay on mobile and Android applications remain future work.

## 16. Missing information and assumptions

**Missing information requiring owner decisions:** the original complete specification (none was supplied); official role names and delegations; station hierarchy and cross-station policy; parcel identifiers, mandatory fields and proof requirements; lifecycle exception/attempt rules; route/bag/manifest rules; subscription pricing/billing and tax; COD ownership, collection, reconciliation and remittance rules; supported currencies and rounding; data retention/privacy/legal jurisdiction; user provisioning and account recovery; mobile device/OS support; hosting/region, RPO/RTO, backup retention, availability/load targets; external carrier/payment/SMS integrations; Arabic dialect, fallback language and address standard; reporting/export requirements; audit retention; approval authority for configuration and financial postings.

**Working assumptions, not approved business facts:** one network may contain multiple stations; a user may have multiple roles but operates within explicit station scope; PostgreSQL is authoritative; clients communicate through versioned JSON REST; Android apps arrive after Phase 1; financial configuration is effective-dated and auditable; posted financial entries are immutable and corrected by reversal; UUIDs, UTC timestamps and integer minor units are suitable technical defaults. Replace any assumption that conflicts with the eventual master specification.
