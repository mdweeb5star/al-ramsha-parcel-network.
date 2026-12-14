# Unified Al-Ramsha Application Architecture

**Decision:** One Al-Ramsha application with role-based workspaces replaces independent role-specific applications and portals.  
**Date:** 2026-12-06  
**Status:** Unified-product direction accepted by the owner; client-stack recommendation documented; migration is staged.

## Product shape

Al-Ramsha will have one client application, one sign-in and session model, one shared navigation shell, one localization system, and one client codebase. A signed-in user sees only workspaces permitted by their server-provided roles and permissions. Users who hold multiple roles can switch between those workspaces without changing accounts.

The same responsive application is delivered as an installable Android app and as a browser/PWA experience. These are platform targets of one product, not separate role-specific applications. Driver, warehouse, merchant, customer, finance, support, and administration are feature modules inside that product. Public parcel tracking is an unauthenticated route within the browser/PWA target and exposes no private customer data.

The server remains the authority for authentication, role and tenant scope, parcel state, pricing, subscription usage, COD, settlements, and financial ledger entries. Hiding a screen or button in the client is not an authorization boundary.

## Client architecture

Use React and TypeScript with a responsive component system and installable PWA behavior. Package the same client for Android through Capacitor. Native capabilities use adapters so the feature modules do not depend directly on platform APIs:

- Authentication/session adapter stores revocable session material securely.
- Scanner adapter uses the camera/barcode library available on the current platform.
- Offline warehouse queue currently uses per-user IndexedDB in browsers and the Android WebView for local receipt/sort scans and receipt scans against a loaded, dispatched manifest. Manifest receipts replay in order with their manifest version; a conflict blocks later receipts for that manifest for review. Manifest creation, dispatch, and close remain online-only. Queue payloads are AES-GCM encrypted in IndexedDB with per-user non-extractable WebCrypto keys; only owner indexes and record IDs remain clear. Version 3 plaintext queues migrate atomically and are cleared after transfer. These keys are not hardware-backed and same-origin compromise can decrypt the queue. Driver failed-delivery attempts are queued per user and replayed with the original event ID and expected parcel version; stale attempts are sent to review. Drivers can also download eligible parcel tracking references and versions for an already-open station session, queue ordinary collection/distribution scans offline, and replay them with stable event IDs and expected versions; recipient QR pickup and opening a session remain online-only. The cached references omit customer identity and their contents are encrypted; only record owner and random record ID are indexed in clear. Successful delivery, QR proof submission, door-fee collection, and intake remain online-only. Hardware-backed key protection remains future work.
- Notification and location adapters request permission only for the relevant, disclosed workflows.
- API client shares typed REST contracts, idempotency, error handling, locale, and trace metadata.

Organize the client by shared shell and business capability, not by separate role applications:

```text
client/unified/
  src/app/                 # sign-in, route guards, navigation, workspace switcher
  src/shared/              # API, design system, locale, error and session handling
  src/features/
    driver/
    warehouse/
    merchant/
    customer/
    operations/
    finance/
    support/
    public-tracking/
  src/platform/            # browser/PWA and Capacitor adapters
  android/                 # generated/maintained Capacitor Android host
```

The current Kotlin driver application is retained during migration as the working reference. Its completed operational flows are ported into the unified client and compared against the server contract before the legacy driver package is retired. Do not delete the current app or its data until the owner accepts feature parity and the unified build is verified on devices.

## Workspace routing and authorization

After sign-in, the client loads the authenticated identity and server-authorized workspace list from `GET /api/v1/auth/me`. The API returns workspace keys mapped from the user's role keys: `platform_admin`/`operations_manager`→`operations`, `driver_operator`/`driver`→`driver`, `warehouse_employee`/`warehouse_manager`→`warehouse`, `merchant`→`merchant`, `individual_customer`→`customer`, `finance_staff`→`finance`, and `customer_support`→`support`. Platform administrators and operations managers also receive the warehouse workspace. It opens the user's default workspace when exactly one is available; otherwise it shows a workspace chooser. Every protected route requires both a relevant workspace grant in the client and server-side permission/tenant/station checks on every API request. A missing or expired grant sends the user back through session refresh or sign-in.

The backend provides the workspace list in `/auth/me`. `client/unified/` implements sign-in, Arabic/English switching, and role-based navigation. Driver, Operations, Warehouse, Merchant, Customer, Support, and Finance screens are present. The Driver workspace lists the authenticated driver's assigned runs and parcels; records delivery outcomes using QR proof or failure notes; starts and ends shifts; and opens schedule-validated collection/distribution sessions with parcel and recipient-pickup scans. Recipient-paid delivery requires a payment method. Driver failed-delivery attempts can be queued in per-user IndexedDB and replayed with the original event ID and expected parcel version; the server checks the two-attempt cap and stale attempts require review. For an already-open station session, drivers can cache eligible parcel tracking references and versions and queue collection/distribution scans offline for replay; the cache omits customer identity and its payload is AES-GCM encrypted in IndexedDB; the same-origin app can still decrypt it. Session opening, recipient QR pickup, successful home delivery, payment, and intake require connectivity. The owner reports successful sign-in and a basic camera QR scan on a physical Android phone. Hardware-backed key storage, role-specific field acceptance, and physical offline/conflict testing remain pending. Operations reads network and fleet resources; Warehouse supports station-held inventory, receive/sort, manifest reconciliation, destination receipt, and offline receipt queueing; Merchant submits parcels using existing UUID-based contracts; Support performs permission-checked parcel lookup; Customer tracking uses a privacy-limited public route. Finance provides setup forms for chart-of-accounts records, versioned account mappings, subscription plans, merchant subscriptions and invoices, with separate approver activation. Finance APIs implement balanced journals, COD collection, cash handover, subscription invoices/allowance use, and settlement generation/approval/payment. Transaction execution remains gated by configured currency/account mappings and approved plans. Physical parcel variances are recorded and escalated without financial adjustment. Refunds support only exact full-journal reversal with manager approval; automatic eligibility and partial refunds are not supported. Manual expense and driver-payment vouchers exist, but per-driver pay rates and expense eligibility are not calculated. External COD/settlement reconciliation and other finance workflows remain pending. Customer account self-service is also pending.

The public tracking route is deliberately separate from authenticated workspaces but remains part of the same application deployment. Visitors can open it directly from the sign-in screen or use the `#track` fragment. `GET /api/v1/public/tracking/{tracking_number}` accepts a tracking identifier and returns the current status plus event statuses/timestamps only; it omits customer identity, contact details, addresses, and event notes. Automated tests verify this privacy boundary. Customer account registration/verification, booking, notification preferences, and support requests are future workflows; their identity-verification and consent rules remain owner decisions.

## Delivery phases under the unified product

Phases 1 and 2 remain the shared backend foundation. Phases 3 through 7 add workspaces to the same shell in sequence:

1. Driver workspace, migrated from the existing native app.
2. Warehouse workspace.
3. Merchant workspace and subscription/shipment functions.
4. Customer workspace and public-tracking route.
5. Operations, administration, finance, and support workspaces.

Finance rules, prices, fees, allowances, and settlement policy remain configurable and must not be invented by the client redesign. Existing Phase 8 financial scope, Phase 9 integration/acceptance, and Phase 10 deployment remain distinct delivery gates.

## Assumptions and constraints

- “One application” means one coherent product, client codebase, account/session system, and role-based shell; Android and browser/PWA are deployment targets of that product.
- Public tracking remains reachable without an account through a privacy-limited route in the unified browser application.
- Backend APIs and PostgreSQL remain shared; this decision does not duplicate or redesign the backend data model.
- The existing driver APK remains available until the unified client has feature parity and is owner-accepted.
- React/TypeScript/PWA with Capacitor is the selected implementation direction to serve both desktop administration and mobile operations from one client. Native integrations remain behind adapters.

## Acceptance criteria

- One branded application is installed or opened for every user role; there are no role-specific package IDs or independently built role portals.
- Sign-in resolves the user's authorized workspaces and supports safe multi-role switching.
- Each workspace enforces the same server-side role, tenant, station, and resource scope as the API.
- The unified client supports Arabic RTL and English LTR throughout the shell and all delivered workspaces.
- Warehouse receipt/sort scans and driver failed-delivery/station-session scans use stable event IDs and explicit conflict review in the current IndexedDB queues. Encryption at rest, complete offline reference data, hardware-backed key storage, and device-level conflict/recovery acceptance remain delivery requirements. The owner reports a successful basic camera QR scan on a physical phone; that does not verify all scan workflows.
- Public tracking is available inside the browser target and never reveals sender/recipient personal data.
- Legacy driver workflows are not removed until the unified client is built, device-verified, and accepted.
