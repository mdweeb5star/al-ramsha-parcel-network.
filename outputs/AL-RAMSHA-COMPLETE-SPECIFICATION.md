# AL-RAMSHA PARCEL NETWORK
## Complete Software Development Specification & Implementation Plan

**Project:** Al-Ramsha Parcel Network (الرمشة)  
**Initial operating market:** Tripoli, Libya  
**Product type:** Integrated parcel collection, sorting, distribution, tracking, and cash-on-delivery platform  
**Application languages:** Arabic and English  
**Architecture:** One unified role-based application, with Android and browser/PWA targets, sharing one backend and database  
**Document purpose:** Master technical specification and implementation roadmap for Codex development

---

# 1. Project Vision

Develop a complete logistics management platform for Al-Ramsha Parcel Network.

The platform will manage the entire parcel lifecycle, from merchant registration and parcel collection through mobile stations, central warehouse sorting, destination distribution, customer collection, optional home delivery, and final financial settlement.

The system must support:

- Merchants using monthly subscription plans.
- Individual customers sending parcels.
- Drivers operating their own vehicles.
- Scheduled mobile collection and distribution stations.
- Central warehouse operations.
- Cash-on-delivery (COD).
- Parcel tracking and proof of collection or delivery.
- Financial management and merchant settlements.
- Administrative management and operational reporting.

The system must be modular, secure, scalable, bilingual, and suitable for real-world operation in Libya.

**Important operating principle:** The system must be designed around Al-Ramsha's mobile-station model, not a traditional network of rented parcel offices.

# 2. Unified Application Structure

Build one Al-Ramsha application with one account/session model, one responsive client codebase, and role-based workspaces. The application is delivered as an installable Android app and a browser/PWA target from the same client product. These are platform targets, not separate role applications. Driver, warehouse, merchant, customer, administration, finance, and support functions are feature workspaces in the same shell.

The recommended client is React and TypeScript with PWA support and a Capacitor Android host. Keep camera/scanner, secure storage, notifications, location, and offline persistence behind platform adapters. All workspaces use the same versioned FastAPI backend and PostgreSQL database. Server-side authentication, permissions, and tenant/station scoping remain mandatory for every request.

## 2.1 Shared application shell

The shared shell provides:

- Secure sign-in, session expiry/revocation handling, and profile settings.
- A workspace chooser and safe switching for users with more than one authorized role.
- Shared Arabic/English localization, RTL/LTR layout, accessible controls, support links, and notification preferences.
- Shared parcel lookup, tracking links, error handling, audit context, sync status, and offline conflict presentation.
- Adaptive navigation for phone, tablet, and desktop browser layouts.

The authenticated identity response supplies the workspaces available to the user. Client route guards improve navigation, while the API remains the authorization boundary. Users never gain access by changing client-side state or URLs.

`GET /api/v1/auth/me` returns the authenticated user, role keys, and authorized workspace keys. The current role-to-workspace mapping is centralized in `app/core/workspaces.py`; changing client-side workspace state never grants API permissions.

## 2.2 Driver workspace

**Users:** Collection and distribution drivers.

- Secure driver profile, assigned service zone/mobile station, schedule, and on-duty navigation.
- Start/end shifts and collection/distribution sessions.
- Register parcels with sender/recipient, items, dimensions, weight, notes, optional photos, and generated labels.
- Scan parcels, review manifests, and record auditable warehouse handover/receipt.
- Receive/sort destination parcels and begin distribution sessions.
- Confirm customer pickup or delivery using the owner-approved QR/OTP method; capture proof and failure notes.
- Record optional home delivery, COD only after financial APIs/rules are approved, returns, and operational incidents.
- Work offline with an encrypted queue and idempotent sync when connectivity returns.

Drivers cannot directly edit financial ledger entries or parcel history.

## 2.3 Warehouse workspace

**Users:** Warehouse operators and supervisors.

- Scan inbound parcels and reconcile driver manifests.
- Record missing, damaged, or additional parcels.
- Sort by destination city/zone and assign bags, cages, or manifests.
- Scan outbound parcels, validate destination and authorization, and record driver handover.
- Search parcels, review warehouse inventory, and report exceptions and daily totals.

Wrong-zone dispatch must be blocked or require a permission-checked, auditable override.

## 2.4 Merchant workspace

**Users:** Registered merchants and online sellers.

- Merchant onboarding, account management, subscription plans and allowance use.
- Individual/bulk shipment registration, recipient details, destination and collection method, labels, and tracking.
- Parcel history, notifications, returns, invoices, and downloadable reports.
- COD balance and settlement statements.

Prices, allowances, service charges, and plan behavior are versioned server configuration; the client displays approved values and never invents financial rules. Merchant access is tenant-scoped.

## 2.5 Customer workspace

**Users:** Individuals sending or receiving parcels.

- Account/profile and shipment booking with sender/recipient, route, collection method, and available payment options.
- Tracking number/QR, shipment timeline, station location/windows, and notifications.
- Receipt confirmation using the owner-approved verification method.
- Support requests and complaints.

The user interface distinguishes sending, receiving, station collection, and optional home delivery.

## 2.6 Operations, administration, finance, and support workspaces

**Users:** Administrators, operations managers, warehouse managers, finance staff, and customer support staff.

- Operational dashboard and reports.
- User/role, service area, mobile station, schedule, driver, vehicle, merchant, parcel, warehouse, and subscription management.
- Audited parcel assignment, exception, return, and support workflows.
- Finance and COD reconciliation, merchant settlements, driver payments, expenses, refunds, and reports, protected by finance-specific permissions and approvals.

Support users receive scoped tracking/customer data and cannot post financial transactions. Administrative and finance actions are audited. The finance workspace is delivered only with the configurable ledger and approval controls in Phase 8.

## 2.7 Public tracking route

Provide a mobile-friendly, unauthenticated tracking route within the browser/PWA target, not a separate application. It accepts a tracking number and shows privacy-filtered status history, destination station, and eligible collection information in Arabic and English. It must not expose sender/recipient names, contact details, or addresses.

# 3. Al-Ramsha Operating Workflow

The system must implement the following operational workflow.

## Stage 1: Merchant Shipment Registration

1. Merchant logs in.
2. Merchant creates a shipment.
3. System checks subscription allowance and service eligibility.
4. System generates a unique tracking number and barcode/QR code.
5. Shipment receives the initial status: `BOOKED`.

## Stage 2: Mobile Collection Station

1. Driver arrives at the designated collection point.
2. Driver starts a collection session.
3. Merchant or customer brings parcels during the scheduled window.
4. Driver scans each parcel.
5. System records the collection location, driver, time, and parcel condition.
6. Parcel status becomes `COLLECTED`.
7. Driver closes the collection session and generates a manifest.

## Stage 3: Central Warehouse Receiving

1. Driver transports collected parcels to the central warehouse.
2. Warehouse operator scans the manifest.
3. System compares expected and received parcels.
4. Missing or additional parcels generate exceptions.
5. Accepted parcels receive status `WAREHOUSE_RECEIVED`.

## Stage 4: Sorting

1. Warehouse operator sorts parcels by destination city and zone.
2. Parcels are assigned to destination bags or dispatch groups.
3. System creates outbound manifests.
4. Each parcel is scanned before dispatch.
5. Status becomes `SORTED` and then `DISPATCHED`.

## Stage 5: Destination Mobile Station

1. Destination driver receives the assigned manifest.
2. Driver scans the parcels.
3. System confirms the destination zone and driver assignment.
4. Parcels become `READY_FOR_COLLECTION`.
5. Customer receives an SMS, push notification, or other configured notification.

## Stage 6: Customer Collection

1. Customer visits the designated mobile station during the scheduled distribution window.
2. Driver searches for or scans the parcel.
3. Customer confirms identity using OTP or QR code.
4. Driver records any COD payment.
5. Customer receives a collection confirmation.
6. Status becomes `COLLECTED_BY_RECIPIENT` or `DELIVERED`, according to the chosen tracking terminology.

## Stage 7: Optional Home Delivery

For eligible parcels:

1. Customer or merchant requests home delivery.
2. System calculates the applicable additional charge.
3. Operations assigns the delivery to a driver.
4. Driver receives the delivery task.
5. Driver records delivery proof and any COD payment.
6. Parcel status becomes `DELIVERED`.

## Stage 8: COD Settlement

1. Driver records collected COD.
2. Cash is handed over to an authorized finance or operations employee.
3. System records the cash handover and reconciliation.
4. Merchant COD balance is updated.
5. Finance generates the merchant settlement.
6. Authorized employee approves payment.
7. Settlement is marked as paid with a reference and timestamp.

# 4. Parcel Status Model

Use a controlled status workflow.

Recommended statuses:

- `BOOKED`
- `COLLECTED`
- `AT_ORIGIN_WAREHOUSE`
- `WAREHOUSE_RECEIVED`
- `SORTED`
- `DISPATCHED`
- `AT_DESTINATION_STATION`
- `READY_FOR_COLLECTION`
- `OUT_FOR_DELIVERY`
- `DELIVERED`
- `COLLECTED_BY_RECIPIENT`
- `DELIVERY_ATTEMPTED`
- `COLLECTION_EXPIRED`
- `RETURN_REQUESTED`
- `RETURN_IN_TRANSIT`
- `RETURNED_TO_SENDER`
- `CANCELLED`
- `LOST`
- `DAMAGED`
- `ON_HOLD`

All status changes must create permanent tracking events containing:

- Parcel ID.
- Previous status.
- New status.
- User or system actor.
- Timestamp.
- Location.
- Related manifest or session.
- Optional notes.
- Evidence or photo reference when appropriate.

Status transitions must be validated by the backend, not just by the mobile application.

# 5. Subscription and Pricing Engine

Develop a configurable pricing and subscription module.

Do not hardcode commercial prices in the application.

The administrator must be able to create and modify:

- Subscription plans.
- Monthly prices.
- Parcel allowances.
- Extra parcel charges.
- Included zones.
- Excluded zones.
- COD fees.
- Home delivery charges.
- Return charges.
- Oversized parcel charges.
- Express service charges.
- Subscription validity.
- Grace periods.
- Renewal rules.

Suggested plan structure:

| Plan | Monthly fee | Included parcels |
|---|---:|---:|
| Starter | Configurable | Configurable |
| Growth | Configurable | Configurable |
| Business | Configurable | Configurable |
| Enterprise | Negotiated | Contract-based |

These are plan categories, not finalized commercial prices.

The system must support:

- Monthly subscription billing.
- Parcel allowance tracking.
- Plan upgrades and downgrades.
- Subscription expiration.
- Renewal reminders.
- Additional parcel charges or plan upgrades.
- Merchant-specific negotiated rates.
- Invoices and payment receipts.

**Important:** Do not create unlimited parcel allowances by default. Subscription capacity must be clearly defined.

# 6. COD and Financial Requirements

The system must maintain separate financial ledgers for:

1. Al-Ramsha operating revenue.
2. Merchant COD money held by Al-Ramsha.
3. Merchant amounts payable.
4. Merchant subscription invoices.
5. Driver payments.
6. Operational expenses.
7. Refunds and adjustments.

Every COD transaction must include:

- Parcel reference.
- Merchant reference.
- Expected COD amount.
- Actual amount collected.
- Collection method.
- Collecting driver or employee.
- Collection timestamp.
- Cash handover record.
- Reconciliation status.
- Merchant settlement reference.

Prevent duplicate COD collection and duplicate settlement.

Use a double-entry accounting design or an equivalent auditable ledger. Financial records must not be silently deleted or overwritten. Corrections must be recorded as reversal or adjustment transactions.

# 7. Technical Architecture

Use a modular, API-driven architecture.

## Backend
- Python.
- FastAPI.
- REST API.
- PostgreSQL.
- SQLAlchemy.
- Alembic database migrations.
- Redis for caching and background jobs where needed.
- Background worker for notifications and scheduled tasks.

## Unified client application
- React and TypeScript in one responsive client codebase.
- Installable PWA for browser, tablet, and desktop use.
- Capacitor Android host for one installable Android application across all roles.
- Shared route shell and role-based feature workspaces; no independent driver, warehouse, merchant, customer, or admin packages/portals.
- Platform adapters for barcode scanning, camera, secure session storage, notifications, location, and offline persistence.
- Encrypted, ordered, idempotent offline queues for driver and warehouse workflows; IndexedDB on browsers and a secure native adapter on Android.
- Public parcel tracking is a privacy-filtered route in the same browser/PWA product.

The existing Kotlin/Compose driver app is a migration reference. Retain it until the unified app has equivalent driver workflows, is built and device-verified, and receives owner acceptance. Do not delete its data or release package before that gate.

## Infrastructure
- Linux VPS or suitable cloud hosting.
- Docker and Docker Compose for development and deployment.
- Nginx reverse proxy.
- HTTPS certificates.
- Automated database backups.
- Centralized application logs.
- Error monitoring.
- Separate development, staging, and production environments.

## Maps and Location
Use a configurable mapping provider.

Do not make the entire system dependent on one provider. Consider the availability, licensing, cost, and map coverage of services usable in Libya.

Location requirements:

- Mobile station coordinates.
- Driver location when on duty and authorized.
- Station geofencing where appropriate.
- Route navigation.
- Location history with retention controls.

# 8. Database Architecture

Design a normalized PostgreSQL database with foreign keys, indexes, constraints, timestamps, and audit records.

Core tables should include:

### Identity and Access
- users
- roles
- permissions
- user_roles
- user_sessions
- devices
- audit_logs

### Customers and Merchants
- merchants
- merchant_contacts
- merchant_documents
- customers
- senders
- recipients
- merchant_users

### Subscriptions and Billing
- subscription_plans
- subscriptions
- subscription_allowances
- subscription_usage
- invoices
- invoice_items
- payments
- merchant_pricing

### Logistics
- parcels
- parcel_items
- parcel_dimensions
- parcel_labels
- parcel_tracking_events
- parcel_exceptions
- parcel_photos
- parcel_returns

### Mobile Stations and Operations
- service_cities
- service_zones
- mobile_stations
- station_schedules
- collection_sessions
- distribution_sessions
- station_capacity
- route_assignments
- route_stops

### Drivers and Vehicles
- drivers
- vehicles
- driver_vehicle_assignments
- driver_shifts
- driver_payments
- driver_expenses

### Warehouse
- warehouses
- warehouse_locations
- warehouse_scans
- manifests
- manifest_items
- sorting_batches
- parcel_bags
- dispatches
- dispatch_items
- handovers

### COD and Finance
- cod_transactions
- cash_handovers
- merchant_settlements
- settlement_items
- financial_accounts
- ledger_entries
- expense_categories
- operating_expenses
- refunds
- financial_adjustments

### Notifications and Support
- notification_templates
- notifications
- notification_delivery_logs
- support_tickets
- support_messages

Use database transactions for parcel handovers, COD recording, settlement, and manifest closure.

# 9. API Specification

Develop versioned REST endpoints under `/api/v1`.

The shared authentication contract includes `POST /auth/token` and `GET /auth/me`; the identity response includes user identity, role keys, and role-derived workspace keys for the unified client.

Suggested endpoint groups:

- `/auth`
- `/users`
- `/merchants`
- `/customers`
- `/subscriptions`
- `/plans`
- `/parcels`
- `/tracking`
- `/stations`
- `/station-schedules`
- `/collection-sessions`
- `/distribution-sessions`
- `/drivers`
- `/vehicles`
- `/routes`
- `/warehouse`
- `/manifests`
- `/sorting`
- `/dispatches`
- `/cod`
- `/settlements`
- `/invoices`
- `/payments`
- `/reports`
- `/notifications`
- `/support`
- `/admin`

Requirements:

- OpenAPI documentation.
- Authentication and authorization.
- Input validation.
- Pagination and filtering.
- Standard error responses.
- Rate limiting.
- Idempotency keys for sensitive transactions.
- Audit logging.
- API tests.
- Consistent timezone handling.

The mobile apps must never be trusted to calculate final financial balances or authorize parcel status transitions.

# 10. Arabic and English Support

Every application must support Arabic and English.

Arabic requirements:

- Right-to-left layout.
- Correct text alignment.
- Arabic labels and messages.
- Arabic-capable fonts.
- Correct handling of Arabic names and addresses.
- Appropriate number and date presentation.

English requirements:

- Left-to-right layout.
- English translations for all user-facing text.
- Consistent terminology.

Provide a language selector in every application.

Store internal status codes and database values in a language-independent format. Translate them in the interface.

Support Arabic and English parcel notifications, invoices, labels, and customer-facing tracking information.

# 11. Security and Data Protection

Implement:

- Secure password hashing.
- Access and refresh token management.
- Role-based access control.
- Device/session management.
- HTTPS.
- Encrypted secrets and configuration.
- Secure file upload and storage.
- Input validation.
- Protection against unauthorized access to other merchants' records.
- Audit logs for sensitive actions.
- Backup and restoration procedures.
- Restricted access to customer and financial data.

A merchant must only access their own shipments, invoices, and COD statements.

A driver must only access assigned operations and the minimum personal information needed to complete them.

Track driver location only during authorized operational periods and disclose the policy to drivers.

# 12. Offline Operation

The unified application's driver and warehouse workspaces must support temporary internet interruptions.

Required offline functions:

- Scan assigned parcels.
- Record collection events.
- Record warehouse scans.
- Record distribution and collection events.
- Store pending transactions securely.
- Synchronize when internet returns.

Every offline transaction must have a unique client-generated identifier.

The backend must prevent duplicate scans and duplicate financial transactions during synchronization.

The app must clearly show:

- Online/offline state.
- Pending synchronization count.
- Failed synchronization.
- Last successful synchronization.

Financial settlement must require server confirmation and must not be treated as complete merely because an offline device recorded it.

# 13. Notifications

Support configurable notifications through:

- Push notifications.
- SMS provider integration.
- Email where appropriate.
- In-app notifications.

Events include:

- Parcel booked.
- Parcel collected.
- Parcel received at warehouse.
- Parcel dispatched.
- Parcel ready for collection.
- Collection reminder.
- Delivery attempt.
- Parcel delivered.
- Return initiated.
- Subscription renewal reminder.
- COD settlement completed.

Use a provider-independent notification service so an SMS provider can be changed without redesigning the unified application.

# 14. Non-Functional Requirements

- Responsive layouts across the browser/PWA and Android targets.
- Fast parcel search.
- Reliable barcode scanning.
- Secure offline synchronization.
- Scalable architecture.
- Database backup and recovery.
- Monitoring and logging.
- Consistent audit trail.
- Automated tests.
- Maintainable source code.
- No hardcoded production credentials.
- No silent data loss.
- No unverified financial transactions.

Define measurable performance targets during the technical design stage. Initial targets should include fast parcel lookup under normal load, reliable synchronization after connectivity returns, and recoverable database backups.

# 15. Implementation Plan for Codex

Codex must develop this project in controlled stages. Do not attempt to generate the entire system in one step.

## Phase 1 — Project Foundation

Deliver:

- Monorepo structure.
- Backend project.
- PostgreSQL database.
- Docker development environment.
- Environment configuration.
- Authentication.
- Role and permission framework.
- Database migrations.
- API documentation.
- Automated backend tests.

Acceptance criteria:

- The backend starts successfully.
- Database migrations run from a clean database.
- Users can log in.
- Roles and permissions are enforced.
- API documentation is available.
- Tests pass.

## Phase 2 — Core Logistics Backend

Deliver:

- Merchant and customer records.
- Driver and vehicle records.
- Service cities and zones.
- Mobile station management.
- Station schedules.
- Parcel creation.
- Tracking events.
- Collection sessions.
- Manifests.
- Warehouse receiving.
- Sorting and dispatch.

Acceptance criteria:

- A parcel can be registered.
- It can be collected at a mobile station.
- It can be handed over to the warehouse.
- It can be sorted and dispatched.
- Every operation creates a traceable event.
- Unauthorized transitions are rejected.

## Phase 3 — Driver Workspace in the Unified Application

Deliver the shared application shell foundation and migrate the driver workspace from the current Kotlin app: sign-in/workspace authorization, dashboard, shifts, station schedule/location, scanning, collection/distribution, parcel intake/labels, proof capture, and offline synchronization.

Acceptance criteria:

- A driver signs into the unified application and sees only authorized workspaces.
- Driver collection, handover, distribution, and proof workflows work against the backend.
- Offline scans synchronize without duplication and conflicts are visible.
- The legacy native driver app remains available until feature parity is reviewed.

## Phase 4 — Warehouse Workspace

Deliver inbound scanning, manifest reconciliation, sorting, destination grouping, bag/cage assignment, outbound dispatch, and exception reporting as a workspace in the same application.

Acceptance criteria:

- Warehouse staff use the same sign-in and application shell.
- Incoming parcels reconcile against driver handovers.
- Parcels sort by zone; incorrect dispatch is blocked or requires audited authorization.
- Outbound handovers are traceable and warehouse offline operations are idempotent.

## Phase 5 — Merchant Workspace

Deliver merchant onboarding, plans/allowance display, subscription management, shipment registration, bulk upload, labels, tracking, COD statements, invoices, and reports in the same application.

Acceptance criteria:

- Merchant shipment registration and allowance accounting reconcile with backend records.
- Plan limits are enforced by server configuration.
- One merchant cannot access another merchant's data.
- No commercial price or financial rule is hardcoded in the client.

## Phase 6 — Customer Workspace and Public Tracking Route

Deliver customer booking, tracking number/QR, notifications, station information, receipt confirmation, and privacy-filtered public tracking within the unified application.

Acceptance criteria:

- Customer can create an eligible shipment and see its authoritative status.
- Authenticated customers see only their own records.
- The public route works on mobile and desktop without exposing private information.
- Customer receipt verification follows the owner-approved QR/OTP method.

## Phase 7 — Operations and Administration Workspace

Deliver operational dashboards, users/roles, stations/schedules, drivers/vehicles, merchants, parcels, warehouse monitoring, subscriptions, audit logs, and support tools in the same application. Finance posting workflows remain permission-scoped and depend on Phase 8 ledger services.

Acceptance criteria:

- Authorized administrators can manage network operations in the unified application.
- Finance permissions prevent unauthorized posting and corrections.
- Reports match underlying records and important actions are audited.
- Support users cannot access unrestricted customer or financial records.

## Phase 8 — Finance and COD Reconciliation

Deliver:

- COD ledger.
- Cash handovers.
- Merchant balances.
- Settlement generation.
- Settlement approval.
- Driver payments.
- Expense recording.
- Financial reports.

Acceptance criteria:

- COD is not counted as Al-Ramsha revenue.
- Cash collected is reconciled with handovers.
- Merchant settlement totals are correct.
- Duplicate settlement is prevented.
- Corrections are auditable.

## Phase 9 — Integration and Testing

Deliver:

- Full integration tests.
- Android device testing.
- API security tests.
- Offline synchronization tests.
- Financial reconciliation tests.
- Arabic RTL testing.
- English LTR testing.
- Performance tests.
- Backup and restore tests.
- Bug fixing.

Acceptance criteria:

- The complete parcel lifecycle works from booking to settlement.
- All role workspaces and Android/browser targets use the same backend rules and permission model.
- No critical security or financial defects remain.
- Test results and known limitations are documented.

## Phase 10 — Production Deployment

Deliver:

- Production server configuration.
- Database deployment.
- HTTPS.
- Backup automation.
- Monitoring.
- Production environment variables.
- Android release builds.
- Signed APKs or Android App Bundles.
- Web application deployment.
- Administrator documentation.
- User manuals.
- Driver and warehouse training documentation.

Do not label an APK as production-ready until it has been built, installed, and tested on real Android devices.

# 16. Recommended Repository Structure

Use a single monorepo for coordinated development.

```text
al-ramsha/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── permissions/
│   │   └── workers/
│   ├── migrations/
│   ├── tests/
│   └── Dockerfile
│
├── client/
│   └── unified/
│       ├── src/app/           # shared shell, auth, routes, workspace switching
│       ├── src/shared/        # API, design system, localization, sync contracts
│       ├── src/features/      # driver, warehouse, merchant, customer,
│       │                      # operations, finance, support, tracking
│       ├── src/platform/      # browser/PWA and native capability adapters
│       └── android/           # Capacitor Android host
├── android/
│   └── driver/                # legacy migration reference; retire after acceptance
│
├── infrastructure/
│   ├── docker/
│   ├── nginx/
│   └── deployment/
│
├── documentation/
│   ├── architecture/
│   ├── database/
│   ├── api/
│   ├── operations/
│   └── user-manuals/
│
├── scripts/
├── docker-compose.yml
└── README.md
```

# 17. Operational Pilot

Before launching the complete network, implement and test a small real-world pilot.

Recommended pilot:

- One central warehouse.
- One driver with an approved and suitable vehicle.
- One defined service zone.
- One designated mobile collection station.
- Fixed collection and distribution windows.
- A small group of subscribed merchants.
- A limited number of parcels per day.
- Optional home delivery as a separate service.

Measure:

- Parcels collected per session.
- Parcels processed per hour.
- Average route distance.
- Fuel cost.
- Driver compensation.
- Vehicle maintenance allowance.
- Warehouse handling cost.
- Cost per parcel.
- Missed collection rate.
- Customer collection rate.
- Return rate.
- COD reconciliation time.
- Revenue per merchant.
- Profitability per station.

Do not expand to additional zones until the pilot demonstrates operational reliability and positive unit economics.

# 18. Important Commercial and Operational Rules

Codex must implement configurable rules, not invent or hardcode business decisions.

The administrator must be able to configure:

- Service zones.
- Mobile station locations.
- Operating schedules.
- Parcel capacity.
- Subscription prices.
- Parcel allowances.
- COD fees.
- Home delivery prices.
- Return charges.
- Driver payment models.
- Customer collection expiry.
- Settlement frequency.
- Notification templates.

The system must support both subscription-based merchants and individual customers paying for shipments.

City-based pricing must be supported. Pricing can later be extended to zone-based or distance-based rules.

# 19. Codex Development Instructions

Treat this document as the master requirements specification.

Before coding:

1. Read the complete specification.
2. Inspect the repository and existing files.
3. Identify missing requirements and technical risks.
4. Produce a detailed architecture document.
5. Produce the database entity relationship diagram.
6. Produce API endpoint specifications.
7. Produce a development task list.
8. Identify required external services and credentials.
9. Identify assumptions that need administrator approval.

During development:

- Work phase by phase.
- Do not skip acceptance criteria.
- Do not replace real functionality with placeholder screens.
- Do not create fake parcel, COD, or financial transactions in production logic.
- Do not hardcode passwords, API keys, prices, or subscription rules.
- Write automated tests for every critical business process.
- Keep the README and technical documentation updated.
- Run migrations and tests after relevant changes.
- Report exactly what has been implemented and what remains incomplete.
- Never claim that an APK or deployment works without actually building and testing it.

At the end of each phase, provide:

- Files created or modified.
- Features implemented.
- Database changes.
- API changes.
- Tests executed and results.
- Known defects.
- Remaining tasks.
- Instructions to run the software.

# 20. Final Definition of Done

The project is complete when:

1. All four Android applications are implemented and tested.
2. The administration web panel is operational.
3. The merchant web portal is operational.
4. The public tracking website is operational.
5. The unified application targets communicate with one secure backend and share one permission model.
6. The database supports the full parcel lifecycle.
7. Mobile station collection and distribution work correctly.
8. Warehouse sorting and dispatch are fully traceable.
9. Merchant subscriptions and parcel allowances work.
10. COD collection and settlement reconcile correctly.
11. Arabic and English interfaces work throughout the system.
12. Offline scanning and synchronization are tested.
13. Role-based permissions and audit logs work.
14. Production deployment and backup procedures are documented.
15. Android release packages have been built and tested on real devices.

**Final objective:** Deliver a real, deployable logistics management platform for Al-Ramsha Parcel Network—not merely a prototype, UI mock-up, or demonstration application.
