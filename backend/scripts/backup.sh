#!/usr/bin/env bash
# PLT-08 backup: one gzipped mongodump archive of the app database, with retention.
#
#   MONGO_URL=... DB_NAME=jb_elite backend/scripts/backup.sh [backup_dir] [retention_days]
#
# Defaults: backup_dir=$BACKUP_DIR or ./backups, retention_days=$BACKUP_RETENTION_DAYS or 14.
# Reads MONGO_URL / DB_NAME from the environment, falling back to backend/.env. Exits non-zero on any failure,
# so a scheduler (cron, CI, Atlas trigger host) can alert on it. Never prints the connection string.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
if [[ -z "${MONGO_URL:-}" || -z "${DB_NAME:-}" ]] && [[ -f "$here/../.env" ]]; then
  set -a; source "$here/../.env"; set +a
fi
: "${MONGO_URL:?MONGO_URL is not set}"
: "${DB_NAME:?DB_NAME is not set}"
DB_NAME="${DB_NAME//\"/}"; MONGO_URL="${MONGO_URL//\"/}"

dir="${1:-${BACKUP_DIR:-./backups}}"
keep_days="${2:-${BACKUP_RETENTION_DAYS:-14}}"
[[ "$keep_days" =~ ^[0-9]+$ ]] || { echo "retention_days must be a whole number" >&2; exit 2; }
command -v mongodump >/dev/null || { echo "mongodump not found (install MongoDB Database Tools)" >&2; exit 3; }
mkdir -p "$dir"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="$dir/jb-$stamp.archive.gz"
tmp="$out.partial"
trap 'rm -f "$tmp"' EXIT

echo "backup: dumping $DB_NAME to $out"
if ! mongodump --uri "$MONGO_URL" --db "$DB_NAME" --gzip --archive="$tmp" --quiet; then
  echo "backup: mongodump failed" >&2
  exit 1
fi
[[ -s "$tmp" ]] || { echo "backup: archive is empty" >&2; exit 1; }
mv "$tmp" "$out"
trap - EXIT
echo "backup: ok $(du -h "$out" | cut -f1) $out"

# retention: drop archives older than keep_days (only our own jb-*.archive.gz files)
find "$dir" -maxdepth 1 -type f -name 'jb-*.archive.gz' -mtime +"$keep_days" -print -delete | sed 's/^/backup: pruned /'
