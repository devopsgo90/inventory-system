# Operations Guide — Local Inventory Management System

Audience: whoever runs and maintains the Docker Compose stack on the host.
All commands are run from the repository root (where `docker-compose.yml`
lives) and assume the `docker` CLI with Compose v2 is on PATH. On this WSL
host `docker` resolves to the Docker Desktop CLI (see Troubleshooting).

Production runs use the explicit file form so the development override is
skipped:

```bash
docker compose -f docker-compose.yml up -d --build
```

The named volume holding all data is **`inventory-system_pgdata`**
(verify with `docker volume ls | grep pgdata`). Losing that volume means
losing the database — see backups below, and never run
`docker compose down -v` outside a deliberate teardown.

> `scripts/backup.sh` and `scripts/restore.sh` (T-805) wrap the manual
> procedures below:
>
> ```bash
> scripts/backup.sh                      # -> backups/inventory-YYYYmmdd-HHMMSS.dump
>                                        #    + .sha256 sidecar; verifies the TOC
> scripts/restore.sh backups/inventory-….dump
>                                        # SAFE default: restores into a throwaway
>                                        # compose project on a fresh volume,
>                                        # prints restored-vs-live row counts,
>                                        # tears it down — a one-command restore test
> scripts/restore.sh backups/inventory-….dump --into-stack
>                                        # replaces the live data behind a typed
>                                        # confirmation (stops backend/nginx first)
> ```
>
> Both scripts fall back to the Windows `docker.exe` CLI automatically when
> the distro has no `docker` on PATH (WSL). The raw commands below remain the
> reference when a script is unavailable or fails partway.

---

## 1. Backup

Recommended: `scripts/backup.sh [OUTPUT_DIR]` (same as `make backup`; also cron-friendly — see §5).
Manual `pg_dump` (custom format — compressed, selective, restore-friendly) if
you need it bare. The variables come from `.env`, so load them first:

```bash
set -a; . ./.env; set +a
mkdir -p backups
docker compose exec -T db pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB" \
  > "backups/backup-$(date +%F).dump"
ls -lh backups/
```

`backups/` and `*.dump` are git-ignored. `-T` disables the TTY allocation
so the binary redirect is never mangled.

Sanity-check a dump without restoring it:

```bash
docker compose exec -T db pg_restore --list /dev/stdin < "backups/backup-$(date +%F).dump" | head
```

What is **not** in a per-database dump: the cluster-level login role
`$APP_DB_USER` (normally `inventory_app`, created by migration `0006_db_roles`)
and its password from `APP_DB_PASSWORD`. The restore procedure below
recreates it; a bare dump cannot.

### Quick data verification after backup (optional)

```bash
docker compose exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c \
  "SELECT (SELECT count(*) FROM items) items,
          (SELECT count(*) FROM stock_transactions) trx,
          (SELECT count(*) FROM audit_logs) audit;"
```

Record the counts so you can compare them after a restore.

---

## 2. Restore

### 2.1 Restore over the existing stack (disaster recovery)

Stop the application first — `pg_restore --clean` needs to drop and
re-create the database, which fails while the backend holds connections.

```bash
set -a; . ./.env; set +a
docker compose stop backend nginx
docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d postgres \
  --clean --create < "backups/backup-2026-12-16.dump"
docker compose up -d
curl -fsS "http://127.0.0.1:${NGINX_HTTP_PORT:-8080}/api/v1/health/ready"; echo
```

`--clean --create` connects to the maintenance database `postgres`, drops
and re-creates `$POSTGRES_DB`, then reloads everything. Non-fatal warnings
about objects that did not exist yet are expected on first `--clean`.

### 2.2 Restore-to-fresh-volume test (run this quarterly, NFR-06)

The scripted version is simply
`scripts/restore.sh backups/inventory-<stamp>.dump` — it restores into a
throwaway project (`inv-restore-<epoch>`, fresh volume), compares row
counts against the live stack, and tears everything down. To see what it
does, or when it fails halfway, run the steps manually:

This proves a backup is actually restorable **without touching the
production volume**: `-p restore-test` gives the stack its own project
name, so its volume is `restore-test_pgdata`.

```bash
set -a; . ./.env; set +a

# 0) keep production running; use another host port for the test UI
export NGINX_HTTP_PORT=8081

# 1) fresh db container + brand-new empty volume (first start = initdb)
docker compose -p restore-test -f docker-compose.yml up -d db

# 2) recreate the restricted application role — pg_dump does not carry it.
#    Skip this if the role already exists in the fresh cluster (it cannot,
#    unless you reuse a cluster); duplicate creation is harmless to check:
docker compose -p restore-test exec -T db psql -U "$POSTGRES_USER" -d postgres -c \
  "SELECT 1 FROM pg_roles WHERE rolname='$APP_DB_USER'" \
  || docker compose -p restore-test exec -T db psql -U "$POSTGRES_USER" -d postgres -c \
     "CREATE ROLE $APP_DB_USER LOGIN PASSWORD '$APP_DB_PASSWORD'"

# 3) restore the dump (drops/recreates $POSTGRES_DB inside the test cluster)
docker compose -p restore-test exec -T db pg_restore -U "$POSTGRES_USER" \
  -d postgres --clean --create < "backups/backup-2026-12-16.dump"

# 4) bring up the full app against the restored data and smoke-test it
docker compose -p restore-test -f docker-compose.yml up -d
#    (migrate runs `alembic upgrade head && python -m app.seed`; both are
#     no-ops against a restored schema at head)
curl -fsS "http://127.0.0.1:${NGINX_HTTP_PORT}/api/v1/health/ready"; echo
open "http://127.0.0.1:${NGINX_HTTP_PORT}"   # log in with real credentials

# 5) verify row counts match the ones you recorded at backup time
docker compose -p restore-test exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c \
  "SELECT (SELECT count(*) FROM items) items,
          (SELECT count(*) FROM stock_transactions) trx,
          (SELECT count(*) FROM audit_logs) audit;"

# 6) tear the test stack down, including its volume
docker compose -p restore-test down -v
```

Pass criteria: health/ready returns 200, you can log in with your normal
username/password (users and password hashes are in the dump), stock
figures on Dasbor match production at backup time, and the counts match.

---

## 3. Admin access recovery

### 3.1 Forgotten admin password

The app has no email reset. An operator with host access sets a new Argon2id
hash directly, using the application's own code inside the backend container,
and forces a change at next login. The secret is passed through the
environment so it never appears in the script body:

```bash
# enter the new secret at the prompt (keeps it out of shell history)
read -rsp "New admin secret: " NEW_ADMIN_PASSWORD && export NEW_ADMIN_PASSWORD
# policy: 10+ chars, not a common value, mixes letters with digits or symbols
docker compose exec -T -e NEW_ADMIN_PASSWORD backend python - <<'PY'
import os
from sqlalchemy import select

from app.core.passwords import hash_password
from app.db.session import session_scope
from app.models.user import User

FORCE_CHANGE = True

db = session_scope()
try:
    user = db.scalar(select(User).where(User.username == "admin"))
    if user is None:
        raise SystemExit("no user 'admin' -- adjust the username filter")
    hashed = hash_password(os.environ["NEW_ADMIN_PASSWORD"])
    user.password_hash = hashed
    user.must_change_password = FORCE_CHANGE
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()
    print("updated user:", user.username)
finally:
    db.close()
PY
```

Adjust `"admin"` to the actual username; the same script unlocks the account
in passing. The user must set their own new secret at the next login (the
forced *"Ganti Kata Sandi"* screen). Note that a direct database change does
**not** revoke live refresh sessions (unlike the UI's *Reset Kata Sandi*,
FR-AUTH-08) — if the account holder may be signed in elsewhere, reset the
password from another admin's "Pengguna" screen instead.
### 3.2 Unlock a temporarily locked account

Accounts lock for 15 minutes after 5 failed logins; the lock clears on its
own. To clear it immediately:

```bash
set -a; . ./.env; set +a
docker compose exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c \
  "UPDATE users SET failed_login_attempts = 0, locked_until = NULL
   WHERE username = 'someuser';"
```

(Or log in as an admin via "Pengguna" and use "Reset Kata Sandi", which
also clears the lock state for practical purposes and revokes sessions.)

---

## 4. Logs, health, and audit data

### 4.1 Container logs

```bash
docker compose logs -f backend      # or: make logs-backend
docker compose logs -f nginx        # or: make logs-nginx
docker compose logs -f db           # or: make logs-db
docker compose logs --tail=200 backend | grep ERROR
```

- Backend logs are structured JSON on stdout with a `request_id` field;
  nginx access logs use a matching JSON format with the same request id,
  so one failed request can be traced across both.
- Passwords, tokens, and cookies are never logged (REQUIREMENTS §8).

### 4.2 Health checks

```bash
make health                                   # liveness through nginx
curl -fsS http://127.0.0.1:8080/api/v1/health/ready   # DB + migrations at head
```

`/api/v1/health/ready` additionally returns a `reconciliation_drift` field
for admins (number of item/warehouse balances whose ledger sum disagrees —
must be `0` or absent for non-admins).

### 4.3 Reading the audit log

UI: "Log Audit" in the Administrasi group (Admin only) — filter by user,
action, entity, and date range.

SQL (raw, e.g. for incident review):

```bash
set -a; . ./.env; set +a
docker compose exec -T db psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c \
  "SELECT created_at, user_id, action, entity_type, entity_id, changes
   FROM audit_logs ORDER BY created_at DESC LIMIT 25;"
```

Recorded actions include: `login_success`, `login_failure`, `logout`,
`password_change`, `user_reset_password`, `refresh_reuse` (token-reuse
detection — treat as a security signal), `user_create`/`user_update`,
`role_create`/`role_update`/`role_delete`, `item_create`/`item_update`/`item_delete`,
`category_*`, `warehouse_*`, `transaction_post`, `transaction_void`.
`user_id` is NULL for failed logins of unknown usernames ("(anonim)" in UI).
The application DB role has no DELETE grant on `audit_logs`.

---

## 5. Scheduled backup example (cron)

Nightly dump via `scripts/backup.sh`, 30 days of retention. Install with
`crontab -e` (adjust paths; the script writes its own sha256 sidecar and
verifies the dump before exiting 0):

```cron
15 2 * * * cd /home/r1z4l/projects/inventory-system && ./scripts/backup.sh /home/r1z4l/backups >> /home/r1z4l/backups/backup.log 2>&1 && find /home/r1z4l/backups -name 'inventory-*.dump*' -mtime +30 -delete
```

- The job runs only when the db container is up (`restart: unless-stopped`
  keeps it up across reboots; with Docker Desktop, the app must also be
  started on Windows login).
- Copy dumps off this machine if the host disk is your only copy — the
  app itself has no off-box shipping (and no email notifications in v1).
- In-app scheduling is intentionally not part of v1 (backlog).

---
## 6. Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `Bind for 0.0.0.1:8080 failed: port is already allocated` (nginx won't start) | Something else owns the port. Set `NGINX_HTTP_PORT=8081` (or another free port) in `.env`, then `docker compose up -d nginx`. `make health` picks the new port up automatically. |
| `docker: command not found` or `Cannot connect to the Docker daemon` on WSL | The CLI normally comes from Docker Desktop's WSL integration (`/usr/bin/docker` → `/mnt/wsl/docker-desktop/cli-tools/usr/bin/docker`). Start Docker Desktop on Windows, wait until it says "running", and retry. If `docker` is absent, `docker.exe compose ...` (Windows binary) drives the same daemon from WSL — you can also set `COMPOSE=docker.exe compose` when invoking make: `make COMPOSE='docker.exe compose' up`. |
| `make test` / backend won't start with `Configuration error: JWT_SECRET must be set and at least 32 characters` (or "still the example placeholder") | The backend validates secrets at startup (REQUIREMENTS §8). Generate one: `openssl rand -hex 32`, put it in `.env` as `JWT_SECRET`, and restart (`docker compose up -d backend`). Same applies to placeholder values of `APP_DB_PASSWORD` / `POSTGRES_PASSWORD` / `BOOTSTRAP_ADMIN_PASSWORD`, and to `APP_DB_PASSWORD` shorter than 10 chars. |
| Backend container restarts instantly; logs show `Configuration error: ...` | See row above — the message lists every offending variable. |
| `nginx` stays "starting", `make health` fails | nginx waits for backend health. Check `docker compose ps`, then `docker compose logs backend` (often a failed `migrate` run, e.g. `POSTGRES_PASSWORD` mismatch after the volume was created with another value). |
| `migrate` fails: `role "..." does not exist` or auth error | The `pgdata` volume was initialised with different `POSTGRES_USER`/`POSTGRES_PASSWORD` than the current `.env`. Restore the original values in `.env`, or accept data loss: `docker compose down -v && docker compose up -d --build`. |
| `pg_restore` warns `role "inventory_app" does not exist` | Expected when restoring into a fresh cluster — `pg_dump` does not export cluster roles. Create the role first (step 2 of §2.2), then re-run the restore. |
| `npm install` / `npm ci` fails with `ECONNRESET` or `ETIMEDOUT` inside WSL | Transient registry/network flakes through the WSL NAT. Just retry; for repeats, run the install from Windows or set `registry=https://registry.npmjs.org` and a longer `fetch-retries=5` in `~/.npmrc`. |
| Login returns 429 | nginx rate-limits `/api/v1/auth/*` to 10 req/min/IP (burst 5). Wait a minute; this is also what an attacker sees. |
| Login returns "account is temporarily locked" (after 5 failures) | Normal 15-minute lockout. Wait, or clear it via §3.2. |
| UI works but every API call fails | Backend unhealthy — `docker compose ps` and `docker compose logs backend`; check `curl http://127.0.0.1:8080/api/v1/health` directly. |
| "Stok Minimum" badge shows a number, list looks stale | The badge refetches every 60 s and after postings; a hard reload proves the API side. |
| Disk full during export / tests | `docker system prune` (careful: removes unused images); old dumps in `backups/` — `make clean-backup`. |

Useful status one-liners:

```bash
docker compose ps                          # health of all four services
docker volume ls | grep pgdata             # data volume present? (inventory-system_pgdata)
docker compose exec -T db pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"
```

---

## 7. Security posture summary

What the default deployment gives you, and its edges:

- **Loopback only.** nginx is the only published port, mapped to
  `127.0.0.1:${NGINX_HTTP_PORT:-8080}` (dev override also maps
  `127.0.0.1:8000` for the API). Nothing else on the LAN can reach the app.
  **Before opening it to the LAN (open question Q2), put TLS in front** —
  the refresh cookie is only marked `Secure` under HTTPS, and credentials
  otherwise cross the wire in plaintext. Until then, keep the `127.0.0.1:`
  prefix in `docker-compose.yml`.
- **Database isolation.** `db` has no published port (dev too) and lives on
  an `internal: true` network; only `backend`/`migrate` can reach it. The
  API connects as the restricted role `inventory_app` — no DDL, no DELETE
  on transactions/audit, UPDATE on transactions limited to void columns.
- **Auth hardening.** Argon2id hashes; access JWT (HS256) lives 15 min and
  only in browser memory; the refresh token is a rotating HttpOnly
  SameSite=Strict cookie (7 days) with reuse detection that revokes the
  whole token family; 5 failed logins lock the account for 15 min; login
  errors never reveal whether the username exists.
- **Edge limits (nginx).** CSP `default-src 'self'`, `X-Content-Type-Options:
  nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`,
  `Permissions-Policy`, hidden server version, 1 MB request body cap, and a
  10 req/min/IP rate limit (burst 5) on `/api/v1/auth/*`.
- **Containers.** backend and nginx run non-root with read-only root
  filesystems (backend uses a `/tmp` tmpfs), `no-new-privileges`, and all
  Linux capabilities dropped; base images are version-pinned.
- **Secrets.** Everything from `.env` (git-ignored); `.env.example` carries
  no real values; the backend refuses to boot with missing, short, or
  placeholder secrets. Generate with `openssl rand -hex 32`.
- **Audit.** Security-relevant events (logins, password changes/resets,
  token reuse, every create/update/deactivate, postings, voids) land in
  `audit_logs`, which the application role cannot delete from.
- Release-phase items still in flight are tracked in `TASKS.md` Phase 8
  (T-801..T-809): the Playwright E2E suite, the security sweep, and the
  dependency audit (`pip-audit`, `npm audit`). Backup/restore automation is
  scripted (T-805); in-app backup scheduling stays on the v1 backlog.

Full design: `REQUIREMENTS.md` §8.
