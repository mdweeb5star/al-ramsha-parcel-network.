#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Encrypted application-level backup for the production Compose stack.
# Keep backup credentials outside the repository in a root-readable env file.
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="${COMPOSE_FILE:-$ROOT_DIR/compose.production.yaml}"
APP_ENV_FILE="${APP_ENV_FILE:-$ROOT_DIR/.env.production}"
BACKUP_ENV_FILE="${BACKUP_ENV_FILE:-/etc/alramsha/backup.env}"

for required_file in "$COMPOSE_FILE" "$APP_ENV_FILE" "$BACKUP_ENV_FILE"; do
  [[ -r "$required_file" ]] || { echo "Required file is missing or unreadable: $required_file" >&2; exit 2; }
done

# Backup credentials must be protected from non-root users.
[[ "$(id -u)" == 0 ]] || { echo "Run this backup as root (for example, with sudo)" >&2; exit 2; }
backup_env_mode="$(stat -c '%a' "$BACKUP_ENV_FILE")"
[[ "$backup_env_mode" == 600 || "$backup_env_mode" == 400 ]] || { echo "$BACKUP_ENV_FILE must have mode 0600 or 0400" >&2; exit 2; }
[[ "$(stat -c '%u' "$BACKUP_ENV_FILE")" == 0 ]] || { echo "$BACKUP_ENV_FILE must be owned by root" >&2; exit 2; }
# Source only the operator-managed backup secrets file, not application dotenv.
# shellcheck disable=SC1090
source "$BACKUP_ENV_FILE"
: "${RESTIC_REPOSITORY:?Set RESTIC_REPOSITORY in $BACKUP_ENV_FILE}"
: "${RESTIC_PASSWORD_FILE:?Set RESTIC_PASSWORD_FILE in $BACKUP_ENV_FILE}"
[[ -r "$RESTIC_PASSWORD_FILE" ]] || { echo "Restic password file is missing or unreadable" >&2; exit 2; }
password_file_mode="$(stat -c '%a' "$RESTIC_PASSWORD_FILE")"
[[ "$password_file_mode" == 600 || "$password_file_mode" == 400 ]] || { echo "$RESTIC_PASSWORD_FILE must have mode 0600 or 0400" >&2; exit 2; }
[[ "$(stat -c '%u' "$RESTIC_PASSWORD_FILE")" == 0 ]] || { echo "$RESTIC_PASSWORD_FILE must be owned by root" >&2; exit 2; }
command -v docker >/dev/null || { echo "Docker is required" >&2; exit 2; }
command -v restic >/dev/null || { echo "Restic is required" >&2; exit 2; }

compose=(docker compose --env-file "$APP_ENV_FILE" -f "$COMPOSE_FILE")
api_container="$("${compose[@]}" ps -q api)"
[[ -n "$api_container" ]] || { echo "The production API container is not running" >&2; exit 2; }
proxy_container="$("${compose[@]}" ps -q proxy)"
[[ -n "$proxy_container" ]] || { echo "The production HTTPS proxy container is not running" >&2; exit 2; }
work_dir="$(mktemp -d)"
api_stopped=0
restart_api() {
  if [[ "$api_stopped" == 1 ]]; then
    "${compose[@]}" start api >/dev/null || echo "WARNING: API restart failed; inspect the production stack immediately" >&2
  fi
  rm -rf -- "$work_dir"
}
trap restart_api EXIT

# Quiesce writes to align database metadata with immutable private media files.
api_stopped=1
"${compose[@]}" stop api
"${compose[@]}" exec -T db sh -ec 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-acl' > "$work_dir/database.dump"
docker run --rm --volumes-from "$api_container" -v "$work_dir:/backup" alpine:3.21 \
  tar -C /var/lib/alramsha/private-media -cf /backup/private-media.tar .
docker run --rm --volumes-from "$proxy_container" -v "$work_dir:/backup" alpine:3.21 \
  tar -C / -cf /backup/caddy-state.tar data config
(
  cd "$work_dir"
  restic backup database.dump private-media.tar caddy-state.tar --tag alramsha --tag production
)
restic forget --tag alramsha --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune
restic check --read-data-subset=5%
echo "Encrypted backup completed and repository check passed: $RESTIC_REPOSITORY"
