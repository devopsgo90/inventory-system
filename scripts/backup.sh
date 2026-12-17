#!/usr/bin/env bash
# backup.sh — dump the inventory database to a portable custom-format file
# (NFR-06). Usage: scripts/backup.sh [OUTPUT_DIR]
#
# Reads credentials from .env at the repo root; never prints them. The
# dump is verified by listing its TOC before the script exits successfully.
set -euo pipefail
cd "$(dirname "$0")/.."

# Host convenience: Windows Docker Desktop CLI when distro has none (WSL).
if ! command -v docker >/dev/null 2>&1; then
  export PATH="$PATH:/mnt/c/Program Files/Docker/Docker/resources/bin"
  docker() { docker.exe "$@"; }
fi
export POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
set -a; . ./.env; set +a

OUT_DIR="${1:-backups}"
mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
FILE="$OUT_DIR/inventory-$STAMP.dump"

docker compose exec -T db pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > "$FILE"

# Verify readability and record integrity before declaring success.
docker compose exec -T db pg_restore --list < "$FILE" > "/tmp/backup-toc-$STAMP.txt" || {
  echo "backup verification failed: pg_restore --list could not read $FILE" >&2
  rm -f "$FILE"; exit 1
}
ROWS=$(grep -cE '^[^;#]' "/tmp/backup-toc-$STAMP.txt" || true)
rm -f "/tmp/backup-toc-$STAMP.txt"
sha256sum "$FILE" | tee "$FILE.sha256" >/dev/null
echo "backup OK: $FILE ($(du -h "$FILE" | cut -f1), $ROWS TOC entries, sha256 sidecar written)"
