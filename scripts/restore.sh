#!/usr/bin/env bash
# restore.sh — restore a backup dump taken by scripts/backup.sh (NFR-06).
#
# Modes:
#   scripts/restore.sh DUMP.dump                # SAFE default: restore into a
#                                               # throwaway stack + fresh volume,
#                                               # report counts, tear it down.
#   scripts/restore.sh DUMP.dump --into-stack   # Replace the MAIN stack's data
#                                               # (explicit confirmation asked).
#
# The default mode doubles as the "restore tested on a fresh volume" proof:
# nothing in the running stack is touched.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1; then
  export PATH="$PATH:/mnt/c/Program Files/Docker/Docker/resources/bin"
  docker() { docker.exe "$@"; }
fi
export POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB
set -a; . ./.env; set +a

DUMP="${1:?usage: scripts/restore.sh DUMP.dump [--into-stack]}"
MODE="${2:-check}"
[ -f "$DUMP" ] || { echo "no such dump: $DUMP" >&2; exit 1; }

restore_into() {  # $1: compose project args
  # --no-privileges: the app DB role is cluster-level (created by migration
  # 0006) and absent in a fresh throwaway cluster; the check cares about
  # schema+data integrity, grants are re-applied by migrations normally.
  $1 exec -T db pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
      --clean --if-exists --no-owner --no-privileges < "$DUMP"
}

if [ "$MODE" = "--into-stack" ]; then
  read -r -p "This REPLACES the live inventory data. Type yes to continue: " ANS
  [ "$ANS" = "yes" ] || { echo "aborted"; exit 1; }
  echo "stopping app containers to quiesce writes…"
  docker compose stop backend nginx >/dev/null
  # restore on top of the existing db: drop+recreate the schema owner db
  docker compose exec -T db psql -U "$POSTGRES_USER" -d postgres \
    -c "DROP DATABASE IF EXISTS $POSTGRES_DB WITH (FORCE);" \
    -c "CREATE DATABASE $POSTGRES_DB OWNER $POSTGRES_USER;" >/dev/null
  restore_into "docker compose"
  docker compose up -d backend nginx >/dev/null
  echo "restore into stack complete; verify via /health and the UI."
else
  PNAME="inv-restore-$(date +%s)"
  echo "restoring into throwaway project '$PNAME' (fresh volume)…"
  docker compose -p "$PNAME" up -d db >/dev/null
  # wait for healthy
  for _ in $(seq 1 60); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$PNAME"-db-1 2>/dev/null)" = "healthy" ] && break
    sleep 2
  done
  restore_into "docker compose -p $PNAME"
  echo "--- row counts restored vs live ---"
  FAILED=0
  for T in users items stock_transactions stock_transaction_lines stock_levels roles; do
    R=$(docker compose -p "$PNAME" exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from $T;" 2>/dev/null || echo ERR)
    L=$(docker compose exec -T db psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from $T;" 2>/dev/null || echo ERR)
    printf "%-24s restore=%-8s live=%s\n" "$T" "$R" "$L"
    if [ "$R" = "ERR" ] || [ "$R" != "$L" ]; then FAILED=1; fi
  done
  echo "tearing down throwaway stack + volume…"
  docker compose -p "$PNAME" down -v >/dev/null
  [ "$FAILED" = "0" ] || { echo "restore test FAILED (count mismatch)" >&2; exit 1; }
  echo "restore test OK (fresh volume, $DUMP)"
fi
