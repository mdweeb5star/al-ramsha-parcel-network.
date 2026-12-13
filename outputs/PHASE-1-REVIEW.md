# Phase 1 Review

**Review result:** The Phase 1 foundation is usable and its stated core acceptance checks passed. The Phase 2 implementation is now in progress after the owner explicitly requested it.

## Evidence reviewed

- FastAPI application startup, versioned API router, OpenAPI generation, health endpoints, JWT authentication, password hashing, inactive-user rejection, permission checks, and initial identity migration.
- The user ran `alembic upgrade head` from Administrator PowerShell against the running PostgreSQL container. The supplied terminal screenshot shows Alembic applying `0001_identity_access` and returning to the prompt without an error.
- Before the Phase 2 changes, the full Phase 1 test suite passed: **7 passed**. Ruff checks passed.
- After adding the initial Phase 2 customer and parcel slice, the expanded suite passed: **9 passed**. The new Alembic head (`0002_customers_parcels`) upgraded a local SQLite validation database successfully. Ruff lint and format checks passed.

## Review notes

### Current authentication update — 2026-12-13

- Added `POST /api/v1/auth/password/change` for authenticated users. It verifies the current password, requires a different replacement with at least 12 characters, revokes existing access tokens by incrementing the password version, and invalidates pending reset links.
- The unified web/PWA/Android shell now exposes a bilingual password-change form. After success, users must sign in again.
- Verification: 10 Phase 1 tests and 43 backend tests pass on isolated SQLite; nine client tests pass and the TypeScript/Vite production build passes.
- Login rate limiting, refresh/session management, and password-change audit events remain outstanding.

- Automated API tests use isolated SQLite; the PostgreSQL migration evidence is from the user's run of revision `0001`. Revision `0002` has not yet been applied to PostgreSQL.
- This workspace had no supplied original master specification or Git repository. The architecture baseline identifies assumptions and missing owner decisions in `AL-RAMSHA-MASTER-SPECIFICATION.md`.
- The permission model is present and exercised, but initial user/role provisioning has no supported admin workflow yet. Do not expose the API as a production service until that workflow is added and reviewed.
- Login rate limiting and the documented self-service password-change endpoint remain follow-up work. They are not silently treated as delivered.
- Station scope currently uses the single `users.station_id` field: station-bound users may act only on parcels whose origin or destination is their station. Cross-station and central-user policy still needs owner confirmation.
- Parcel transition edges are the proposed baseline from the master specification. Cancellation cutoffs, delivery proof, attempt limits, and return rules remain configurable/open decisions and must be confirmed before production use.

## Phase 2 work started

Implemented customer records, parcel registration and lookup, append-only lifecycle events, idempotent client event IDs, expected-version checks, station scope checks, and the proposed lifecycle transition map. Financial fields and prices were not added.

Remaining Phase 2 acceptance work includes PostgreSQL migration verification for revision `0002`, stronger duplicate/conflict/concurrency coverage, owner confirmation of lifecycle rules, and final API contract review.
