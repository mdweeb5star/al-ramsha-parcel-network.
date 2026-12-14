# Hetzner production deployment

**Selected target:** Hetzner Cloud, Nuremberg (`nbg1`, EU Central), one Ubuntu 24.04 LTS server, regular-performance `CPX32` (4 vCPU, 8 GB RAM, 160 GB NVMe), with a Primary IPv4. Deploy the existing `compose.production.yaml` stack on this host. This is a single-host production starting point; it is not a highly available multi-node design.

The CPX32 is selected over a cost-optimized test plan to give PostgreSQL and the API/web containers headroom on one machine. Hetzner's June 15, 2026 Germany/Finland list price is €35.49/month excluding VAT and IPv4; Primary IPv4 is €0.50/month excluding VAT. Automated server backups add 20% of server price (about €7.10/month at that listed price). Prices and capacity availability can change; verify them in the Hetzner Console before ordering.

## Provisioning settings

Create a Hetzner Cloud project and add a personal SSH public key before creating the server. Do not create a root password or place a Cloud API token in this repository.

| Setting | Value |
|---|---|
| Location | Nuremberg, Germany (`nbg1`) |
| Plan | Regular Performance `CPX32`; 4 vCPU, 8 GB RAM, 160 GB NVMe |
| Image | Ubuntu 24.04 LTS |
| Public networking | Primary IPv4 and IPv6 |
| Backups | Enable daily server backups (7 provider-managed restore points) |
| Firewall inbound | TCP 80 and 443 from `0.0.0.0/0` and `::/0`; TCP 22 only from the operator's fixed public IP/CIDR |
| Firewall outbound | Allow required outbound DNS, HTTPS, package and time traffic; do not open PostgreSQL port 5432 publicly |
| SSH | SSH key only; disable password login and root SSH login after confirming key-based sudo access |
| Server name | `alramsha-prod-01` |

If the operator has no fixed public IP, use Hetzner's browser console for initial administration and decide on a controlled VPN/bastion before allowing SSH from the whole Internet. Do not use a world-open SSH rule as the default.

## Domain and TLS

Use a domain owned by Al-Ramsha (for example, `app.<owned-domain>`; this is a placeholder, not a proposed registration). In the domain's DNS control panel, create an `A` record pointing to the server's Primary IPv4. Add an `AAAA` record only after confirming the host's IPv6 route and firewall are working; otherwise omit it until verified.

Set `SITE_ADDRESS` to that exact hostname and `ACME_EMAIL` to an actively monitored mailbox in `.env.production`. Caddy obtains and renews HTTPS certificates when public DNS resolves correctly and inbound TCP 80/443 reach the server. Expose the app only through Caddy; do not publish API or PostgreSQL ports directly.

## Application deployment

From a clean Ubuntu host, install Docker Engine and the Docker Compose plugin from Docker's official Ubuntu repository, then:

1. Create a dedicated deployment account with sudo access and install its SSH key. Apply OS security updates and enable automatic security updates.
2. Check out the reviewed application release into `/opt/alramsha/app`. Restrict repository access to the deployment account.
3. Copy `/opt/alramsha/app/.env.production.example` to `/opt/alramsha/app/.env.production`, set owner to the deployment account, and mode `0600`. Generate a unique long random database password and a separate random JWT secret (at least 32 bytes). Never send or commit either secret.
4. Set the owned public hostname, ACME email, production CORS origin, support email, and production database URL. Ensure `DATABASE_URL` uses the `db` Compose service and URL-encodes reserved characters in the database password.
5. From `/opt/alramsha/app`, deploy with:

   ```sh
   docker compose --env-file .env.production -f compose.production.yaml up --build -d
   docker compose --env-file .env.production -f compose.production.yaml ps
   docker compose --env-file .env.production -f compose.production.yaml logs --tail=100 migrate api proxy
   ```

6. Verify `https://<owned-hostname>/api/v1/health/ready`, the web application, login, and a user-authorized parcel read. Check logs and make sure the migration/seed job completed before directing users to it.

The migration job runs Alembic and idempotently seeds Tripoli and zones T01–T08. Production financial plans and account mappings are not seeded by migrations; configure them through reviewed finance workflows before enabling live accounting. Do not copy the local development database into production without a separately reviewed migration and data-protection plan.

## Backup configuration

Use two layers, both covering PostgreSQL data and private parcel media:

1. Enable Hetzner's daily server backups. The provider keeps seven disk restore points; these are a host-recovery layer and do not replace application-level database backups.
2. Create a private Hetzner Object Storage bucket in `nbg1` for an encrypted offsite backup repository. Create a dedicated S3 credential restricted to that bucket and keep it only in a root-readable environment file on the server. Use an encryption-capable backup client (Restic is the selected implementation) with repository encryption enabled. Back up a PostgreSQL custom-format dump and `/var/lib/alramsha/private-media` every night. Do not back up a live PostgreSQL data directory by simply copying its files.

Install the repository's `deploy/systemd/alramsha-backup.service` and `.timer` under `/etc/systemd/system/`, then run `systemctl daemon-reload && systemctl enable --now alramsha-backup.timer`. Create `/etc/alramsha/backup.env` and its Restic password file as root with mode `0600`; populate `RESTIC_REPOSITORY`, the provider S3 endpoint/access credentials, and `RESTIC_PASSWORD_FILE` there. Never commit those files. Run `systemctl start alramsha-backup.service` once, inspect `systemctl status` and `journalctl -u alramsha-backup.service`, then complete the isolated restore procedure before accepting the backup as verified.

Install `deploy/systemd/alramsha-support-escalation.service` and `.timer` to the same systemd directory and run `systemctl daemon-reload && systemctl enable --now alramsha-support-escalation.timer`. The worker checks every five minutes and idempotently flags overdue standard tickets in the manager support queue. Check it with `systemctl list-timers alramsha-support-escalation.timer` and `journalctl -u alramsha-support-escalation.service`. This job does not send email or SMS; external alert delivery remains unconfigured.

Approved recovery targets: one successful offsite backup per day, 30-day retention, RPO no greater than 24 hours, and RTO no greater than 8 hours. `scripts/backup_production.sh` keeps 30 daily Restic snapshots and checks repository integrity after each backup. Schedule it daily using the systemd unit and timer in `deploy/systemd/`. Restore-test quarterly in an isolated environment and time the complete database plus private-media recovery to verify the 8-hour RTO. Configure a monitor to alert `mdweeb5star@gmail.com` if the daily job fails or no successful snapshot exists within 24 hours. Keep the Restic repository password in the organization's password manager and retain a recovery copy separate from the server. Object Storage supports object locking; enable it if the account workflow supports the required retention policy.

Do not mark backups as operational until the first encrypted upload and an isolated restore of both the database and media have succeeded. Hetzner Object Storage charges hourly while a bucket is active, includes a quota, and applies usage charges beyond it; review the current Console price and set billing alerts before enabling it.

## Current deployment boundary

The repository's Docker/Caddy production stack is provider-neutral and ready to deploy on this selected host. This document records target settings but does not create cloud resources. A domain name, provider account/payment setup, and public SSH administration CIDR are external inputs. No provider credentials are stored here. Until the host, DNS, backup bucket, and restore verification exist, the service is **not publicly deployed or production-ready**.

## Official references

- [Hetzner Cloud locations](https://docs.hetzner.com/cloud/general/locations/)
- [Hetzner June 15, 2026 Cloud price adjustment](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/)
- [Hetzner regular-performance server specifications](https://www.hetzner.com/cloud/regular-performance/)
- [Hetzner Primary IPv4 pricing](https://docs.hetzner.com/general/infrastructure-and-availability/ipv4-pricing/)
- [Hetzner backup and snapshot behavior](https://docs.hetzner.com/cloud/servers/backups-snapshots/overview/)
- [Hetzner backup billing](https://docs.hetzner.com/cloud/billing/faq/)
- [Hetzner Object Storage](https://www.hetzner.com/storage/object-storage/overview/)
- [Docker Compose production guidance](https://docs.docker.com/compose/how-tos/production/)
- [Caddy automatic HTTPS requirements](https://caddyserver.com/docs/automatic-https)
