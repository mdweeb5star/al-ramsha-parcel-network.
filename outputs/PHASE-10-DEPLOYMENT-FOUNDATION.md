# Phase 10 — Deployment Foundation

**Status:** Container deployment scaffold only; production deployment is not complete.  
**Reviewed:** 2026-12-07

## Included

- `Dockerfile` builds the FastAPI service on Python 3.12, runs as an unprivileged user, and includes a liveness check.
- `client/unified/Dockerfile` builds the React client with Node 24 and serves the static bundle through an unprivileged Nginx image.
- `compose.production.yaml` defines PostgreSQL, a one-shot Alembic migration and Tripoli master-data seed job, API, web client, and Caddy reverse proxy. PostgreSQL is on an internal network; the proxy is the only service publishing ports. The API waits for migrations/seeding and a healthy database before starting.
- `deploy/Caddyfile` routes `/api/v1/*` to FastAPI and other routes to the web client, with automatic HTTPS configured for the supplied site address.
- `.env.production.example` documents required environment values. `.env.production` is ignored by Git and must be created locally from the example with real values before deployment.
- Production settings reject a non-PostgreSQL database URL, enabled API docs, relative media path, short JWT secret, and placeholder/development JWT secret.
- Support is assigned to manager `mdweeb5star@gmail.com`, with daily coverage 09:00–19:00 `Africa/Tripoli`. Urgent security, data exposure, major service outage, or financial incidents escalate immediately to the platform administrator at the same address. Standard unresolved issues escalate to that administrator after one coverage hour. The local support workspace displays this policy through `GET /api/v1/public/support-contact`.

## Static validation performed

- `docker compose --env-file .env.production -f compose.production.yaml config --quiet` completed successfully using a temporary copy of the example settings; the temporary `.env.production` file was removed afterward.
- A temporary local Compose stack with generated throwaway secrets applied all migrations, reached API health, and served both the HTTPS readiness endpoint and web homepage. The stack, volumes, and temporary settings were removed.
- `docker build -t alramsha-api:phase10 .` and the unified web image build both completed successfully. The API image imported the application and generated OpenAPI for 88 paths; the web image returned HTTP 200 from an isolated local container.
- `ruff check app tests alembic scripts` passed. `pytest -q` passed: 37 tests on isolated SQLite and 37 tests against a freshly migrated disposable PostgreSQL 17 container. Client offline sync tests report 6 passed; the client production build and `npm audit` (zero vulnerabilities) passed.
- The PostgreSQL 17 test database was backed up with `pg_dump`, restored into a separate empty database, and verified at migration head `0016_journal_reversals`. This was a database-only local exercise, not an encrypted offsite or media backup test.
- The latest API and unified web container images built successfully, and production Compose configuration parsed using only temporary example settings. CI is configured to run the full migration chain against PostgreSQL 16, client unit/audit/build checks, and Android targets; hosted CI has not yet run.
- Support contact API and configuration are covered by automated tests; production support email and hours are set in `.env.production.example`.
- The owner-provided Tripoli city and T01–T08 zones are configured in the local database using the idempotent `scripts/seed_tripoli_network.py`; the production migration job runs the same seed after Alembic. Conflicting existing names fail the seed with an explicit message instead of silently overwriting them.
- Local PostgreSQL remains at `0016_journal_reversals (head)`. The unified Capacitor Android app assembled, installed, launched, and displayed the sign-in screen; Arabic RTL and English LTR rendering were visually checked on the emulator. Production URL, physical-device testing, and release signing remain deployment inputs. A 100-request local readiness baseline measured median 5.86 ms and p95 25.07 ms; it is not a capacity guarantee or SLO.

The images were built and exercised in the isolated local stack; nothing was deployed to a public host. Compose parsing and local HTTPS do not prove public DNS, firewall rules, external certificate issuance, production data migration safety, monitoring, or backup recovery.

## Operator setup after infrastructure decisions

The selected provider target and its deployment, network, DNS, TLS, and backup settings are recorded in [the Hetzner production deployment guide](../deploy/hetzner/README.md). Cloud resources and DNS have not yet been provisioned.

1. Provision a Linux host or container platform, assign a public DNS A/AAAA record, and allow inbound TCP 80/443 (and UDP 443 if HTTP/3 is desired).
2. Copy `.env.production.example` to `.env.production`; replace every placeholder. Generate independent long random values for the PostgreSQL password and JWT secret. URL-encode special characters in the password embedded in `DATABASE_URL`. Set `SITE_ADDRESS`, `ACME_EMAIL`, and `SUPPORT_OWNER_EMAIL` to real accountable values.
3. Review image pinning, firewall policy, monitoring, log retention, database resource sizing, media capacity, and secret delivery for the chosen host.
4. Build and start with `docker compose --env-file .env.production -f compose.production.yaml up --build -d`. The one-shot migration job applies Alembic migrations and seeds the owner-provided Tripoli city/zones; name conflicts stop startup for review.
5. Check `docker compose --env-file .env.production -f compose.production.yaml ps`, inspect migration/API/proxy logs, then verify `https://<SITE_ADDRESS>/api/v1/health/ready` and the public client.
6. Configure and test encrypted backups for PostgreSQL, private media, and Caddy state. Perform a restore into an isolated environment before accepting production traffic.

The repository includes `scripts/backup_production.sh` to quiesce API writes, create a PostgreSQL custom-format dump, archive private media and Caddy state, upload all three through encrypted Restic storage, apply the documented retention window, and check the repository. Initialize the Restic repository once with the protected credentials before the first scheduled run. This briefly stops API writes; select a low-traffic maintenance window before scheduling it. `scripts/verify_production_backup.sh` restores the latest snapshot to a disposable PostgreSQL 16 container, validates the media/Caddy archives, and never touches a live database. Both scripts require `/etc/alramsha/backup.env` and the Restic password file to be root-owned with mode `0600` or `0400`, a Restic repository, and provider credentials. CI checks their Bash syntax. These scripts are not yet evidence of an offsite backup: a real repository, credentials, first upload, restore drill, and alerting still need infrastructure setup.

Do not use the example credentials or deploy until real secrets and the infrastructure controls above are in place.

## Decisions required to finish Phase 10

- Hosting provider/region, public domain, DNS administrator, TLS contact email, and network ownership.
- Backup target, encryption/key ownership, retention, restore testing cadence, RPO, and RTO.
- Monitoring/alert recipient, after-hours on-call process beyond email escalation, log retention and privacy requirements.
- Production data migration and rollout approval, including a rollback procedure.
- Mobile signing/release channel and device support plan.
- Evidence and customer-data retention periods.

The finance implementation is explicitly a configurable foundation, not production-ready accounting. The unresolved commercial and financial behaviors listed in [the requirements crosswalk](REQUIREMENTS-CROSSWALK.md) must be completed and reviewed before enabling live transactions.
