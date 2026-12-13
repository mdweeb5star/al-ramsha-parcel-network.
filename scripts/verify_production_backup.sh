#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Restore only to a temporary directory; never writes to a live database.
BACKUP_ENV_FILE="${BACKUP_ENV_FILE:-/etc/alramsha/backup.env}"
[[ -r "$BACKUP_ENV_FILE" ]] || { echo "Required file is missing or unreadable: $BACKUP_ENV_FILE" >&2; exit 2; }
[[ "$(id -u)" == 0 ]] || { echo "Run verification as root (for example, with sudo)" >&2; exit 2; }
backup_env_mode="$(stat -c '%a' "$BACKUP_ENV_FILE")"
[[ "$backup_env_mode" == 600 || "$backup_env_mode" == 400 ]] || { echo "$BACKUP_ENV_FILE must have mode 0600 or 0400" >&2; exit 2; }
[[ "$(stat -c '%u' "$BACKUP_ENV_FILE")" == 0 ]] || { echo "$BACKUP_ENV_FILE must be owned by root" >&2; exit 2; }
# shellcheck disable=SC1090
source "$BACKUP_ENV_FILE"
: "${RESTIC_REPOSITORY:?Set RESTIC_REPOSITORY in $BACKUP_ENV_FILE}"
: "${RESTIC_PASSWORD_FILE:?Set RESTIC_PASSWORD_FILE in $BACKUP_ENV_FILE}"
[[ -r "$RESTIC_PASSWORD_FILE" ]] || { echo "Restic password file is missing or unreadable" >&2; exit 2; }
password_file_mode="$(stat -c '%a' "$RESTIC_PASSWORD_FILE")"
[[ "$password_file_mode" == 600 || "$password_file_mode" == 400 ]] || { echo "$RESTIC_PASSWORD_FILE must have mode 0600 or 0400" >&2; exit 2; }
[[ "$(stat -c '%u' "$RESTIC_PASSWORD_FILE")" == 0 ]] || { echo "$RESTIC_PASSWORD_FILE must be owned by root" >&2; exit 2; }
command -v restic >/dev/null || { echo "Restic is required" >&2; exit 2; }
command -v docker >/dev/null || { echo "Docker is required for isolated restore verification" >&2; exit 2; }
work_dir="$(mktemp -d)"
restore_container="alramsha-restore-check-$(basename "$work_dir")"
cleanup() {
  docker rm -f "$restore_container" >/dev/null 2>&1 || true
  rm -rf -- "$work_dir"
}
trap cleanup EXIT
restic check
restic restore latest --tag alramsha --target "$work_dir/restore"
dump_path="$(find "$work_dir/restore" -type f -name database.dump -print -quit)"
media_path="$(find "$work_dir/restore" -type f -name private-media.tar -print -quit)"
proxy_path="$(find "$work_dir/restore" -type f -name caddy-state.tar -print -quit)"
[[ -n "$dump_path" && -n "$media_path" && -n "$proxy_path" ]] || { echo "Latest snapshot is missing expected backup files" >&2; exit 1; }
tar -tf "$media_path" >/dev/null
tar -tf "$proxy_path" >/dev/null
docker run -d --rm --name "$restore_container" \
  -e POSTGRES_PASSWORD=temporary-restore-check-only -e POSTGRES_DB=restorecheck \
  -v "$work_dir/restore:/restore:ro" postgres:16 >/dev/null
ready=0
for _ in $(seq 1 30); do
  if docker exec "$restore_container" pg_isready -U postgres -d restorecheck >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
[[ "$ready" == 1 ]] || { echo "Temporary PostgreSQL restore container did not become ready" >&2; exit 1; }
docker exec "$restore_container" sh -ec 'dump=$(find /restore -type f -name database.dump -print -quit); test -n "$dump"; pg_restore --exit-on-error --no-owner --no-acl -U postgres -d restorecheck "$dump"'
table_count="$(docker exec "$restore_container" psql -U postgres -d restorecheck -Atc "SELECT count(*) FROM pg_tables WHERE schemaname='public'")"
[[ "$table_count" =~ ^[1-9][0-9]*$ ]] || { echo "Temporary restore contains no public tables" >&2; exit 1; }
echo "Latest encrypted snapshot restored to a disposable PostgreSQL container ($table_count public tables); media and Caddy archives are readable. No live data was changed."
