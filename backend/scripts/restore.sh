#!/usr/bin/env bash
# PLT-08 restore: load a backup.sh archive into a target database.
#
#   backend/scripts/restore.sh <archive.gz> <target_db> [--force]
#
# Refuses to restore into the live database ($DB_NAME) unless --force is given. With --force, existing
# collections in the target are dropped first (mongorestore --drop). Restores into another name rename the
# namespaces (source db -> target db), so a drill never touches live data.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
if [[ -z "${MONGO_URL:-}" || -z "${DB_NAME:-}" ]] && [[ -f "$here/../.env" ]]; then
  set -a; source "$here/../.env"; set +a
fi
: "${MONGO_URL:?MONGO_URL is not set}"
DB_NAME="${DB_NAME:-}"; DB_NAME="${DB_NAME//\"/}"; MONGO_URL="${MONGO_URL//\"/}"

archive="${1:-}"; target="${2:-}"; force="${3:-}"
if [[ -z "$archive" || -z "$target" ]]; then
  echo "usage: restore.sh <archive.gz> <target_db> [--force]" >&2; exit 2
fi
[[ -f "$archive" ]] || { echo "restore: archive not found: $archive" >&2; exit 2; }
[[ -z "$force" || "$force" == "--force" ]] || { echo "restore: unknown option $force" >&2; exit 2; }
if [[ "$target" == "$DB_NAME" && "$force" != "--force" ]]; then
  echo "restore: refusing to overwrite the live database '$DB_NAME' without --force" >&2; exit 4
fi
command -v mongorestore >/dev/null || { echo "mongorestore not found (install MongoDB Database Tools)" >&2; exit 3; }

# the archive holds one database; map whatever it is called onto the target name
args=(--uri "$MONGO_URL" --gzip --archive="$archive" --nsFrom='$db$.$coll$' --nsTo="$target."'$coll$')
[[ "$force" == "--force" ]] && args+=(--drop)
echo "restore: $archive -> $target"
mongorestore "${args[@]}" --quiet
echo "restore: ok"
