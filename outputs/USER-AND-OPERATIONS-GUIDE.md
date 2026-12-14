# Al-Ramsha User and Operations Guide

**Status:** Guide for the current test application. Screen availability depends on the signed-in account's assigned roles and permissions. This guide does not certify production readiness.

## Access the application

Open the deployed test web client at [Al-Ramsha test application](https://alramsha-mdweeb5star-test-web.onrender.com). For local development, start the API and the unified client as described in the repository README. Use the account identifier and password assigned by an administrator. Driver accounts may sign in with their registered phone number or email. Choose Arabic or English on the sign-in screen; Arabic uses right-to-left layout.

If the test service has been idle, its first request may take longer while the free instance starts. If sign-in fails, check the account identifier, account status and role assignment with the administrator. The self-service reset screen can send email or SMS only when that channel is configured and the user has an active registered contact. Never share a reset link or QR code.

## Workspaces

### Driver

1. Sign in and open **Driver**. Confirm the assigned shift/run and station shown for the account.
2. For a parcel assigned to the delivery run, open its details. Record a successful delivery only with the recipient QR proof. If delivery fails, choose the applicable reason and enter driver notes. The server limits delivery attempts to two.
3. Recipient-paid home delivery requires the payment method at the door; the server records the configured 10 LYD charge and receipt together with delivery evidence. Merchant-paid charges are handled through monthly invoicing.
4. For collection/distribution, open a station session only while the station schedule and shift permit it. If the phone says no active session is saved, choose the same service and date and tap **Open session**; the API resumes that day's existing open session instead of creating a duplicate. Scan parcel references; recipient pickup requires the one-time QR.
5. Before going offline, tap **Prepare parcels for offline scans** inside the open session and wait for the cached count. When offline, only failed delivery attempts and scans for an already-open station session can be queued. Review conflicts before discarding or retrying. Queue contents are AES-GCM encrypted in IndexedDB and version 3 queued records migrate on first use. The non-extractable WebCrypto keys are not hardware-backed; a compromised app origin can access decrypted queue contents.

### Warehouse

1. Open **Warehouse** and confirm the station scope. Review station-held inventory before handling a parcel.
2. Record receipt and sorting scans with the parcel's actual physical movement. For dispatch, prepare the manifest/container and verify expected parcel counts and destination.
3. At destination, reconcile expected, received, missing, extra and damaged parcels. Close a receipt only after reviewing the list; mismatches are recorded as variances for follow-up.
4. Offline receipt/sort scans and scans against an already-loaded dispatched manifest can be queued. Manifest creation, dispatch and close require connectivity. Conflicts require review; do not repeat the physical handover to resolve a sync error.

### Merchant

1. Open **Merchant** and choose an account assigned to your user. Create customer contacts in that merchant's customer book before registering parcels for them.
2. Register a parcel using the available contact and station choices. Merchant users can list their own parcel references and download the bounded CSV export. The export omits customer names and contact details.
3. Use the subscription/invoice summary to review account status. A missing plan, account mapping, or subscription must be configured by authorized Finance staff; do not assume a quote or charge from the shipment form.

### Customer and public tracking

- Public tracking exposes parcel status and event times, not addresses or contact details.
- A customer account can be requested only for an existing customer contact with a matching email, and requires email verification. Once verified, it displays parcels linked to that customer record and allows requester-scoped support requests.
- Online parcel booking and customer delivery of recipient QR pickup codes are not available in the current client.

### Operations and administration

- Operations users review service-network and fleet resources according to their permissions. Administrators manage user profiles, roles/permissions, and audit records from the administration workspace.
- Role changes affect server authorization. Do not assign broad permissions just to make a hidden screen visible. Contact the platform administrator if a required workspace is absent.
- User creation and station/merchant assignment are performed through authorized administration API workflows; the current Administration workspace provides profile editing and protected exports. Never share administrator credentials.

### Support

- Customers and merchant users can open support requests scoped to their own account. Support managers triage, reply, and update status.
- Current coverage is assumed daily, 09:00–19:00 Africa/Tripoli. Urgent cases are flagged for immediate escalation; standard cases are flagged after one coverage hour. A five-minute systemd timer template can mark overdue standard tickets in the manager queue when installed on the production host. Email/SMS alert delivery is not configured, so the manager must monitor the queue.

### Finance

- Finance users configure versioned plans and account mappings, issue subscription invoices, review vouchers, and use ledger/trial-balance reports and CSV exports according to their permissions.
- Live amounts are not implied by UI defaults. The owner-configured test plans are Starter 200 LYD/50 parcels, Growth 300 LYD/110, Business 600 LYD/250; Enterprise is negotiated. Each merchant needs its own receivable and COD mappings and subscription before invoicing or settlement.
- Drafts and payments use maker/checker permissions where implemented. Never approve your own financial draft. Do not treat the test ledger as production accounting: refund policy, variance disposition, external bank/cash reconciliation, tax and evidence controls need approved policies and acceptance testing.

## Operational recovery

- Check API readiness at `/api/v1/health/ready`; API docs are available at `/docs` only where enabled.
- Database migrations run from the project folder with `alembic upgrade head` after setting `DATABASE_URL` (PowerShell virtual-environment command: `.\.venv\Scripts\alembic.exe upgrade head`). Do not manually edit the migration revision table.
- Production backups use `scripts/backup_production.sh` and should be scheduled only after provider credentials and a low-traffic maintenance window are configured. The script briefly stops API writes. Verify recovery with `scripts/verify_production_backup.sh`, which restores into a disposable PostgreSQL container.
- For production incidents, the named accountable manager is `mdweeb5star@gmail.com`; use the organization's approved incident and after-hours process once configured.

## Known limitations

This is the implemented test application, not a completed production release. Offline queue data is app-layer encrypted, but the key is not hardware-backed and same-origin compromise is not mitigated. The owner reports that sign-in and a basic camera QR scan worked on a physical Android phone; broader role-specific workflows and offline field acceptance remain unverified. The test Render service may sleep. Production domain/DNS, host provisioning, secret setup, automated alert delivery, a real offsite backup and restore drill, mobile signing, external COD/settlement reconciliation, monetary variance disposition, and external financial reconciliation remain pending. Refunds are limited to exact full-journal reversals with manager approval; physical parcel variances are recorded and escalated without financial adjustment.
