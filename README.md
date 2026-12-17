# Local Inventory Management System

Web-based inventory management that runs entirely on your machine via
Docker Compose: items, categories and warehouses as master data; stock in
(**Penerimaan**) and stock out (**Pengeluaran**) documents with
idempotent posting and a never-negative stock engine; a transaction
history with void-and-reverse corrections; current stock and minimum-stock
alerts; a dashboard; Excel exports; and role-based authentication (Admin /
Manager / Staff / Viewer, Argon2id + rotating refresh sessions, full audit
log). The UI is in Indonesian; code and docs are in English.

| Piece | Where |
|-------|-------|
| Operations (backup, restore, recovery, troubleshooting) | [docs/operations.md](docs/operations.md) |
| End-user walkthrough per menu | [docs/user-guide.md](docs/user-guide.md) |
| REST API reference | [docs/api.md](docs/api.md) (regenerate: `make docs-api`) |
| Design | [REQUIREMENTS.md](REQUIREMENTS.md) |
| Roadmap / status | [TASKS.md](TASKS.md) |
| Release notes | [CHANGELOG.md](CHANGELOG.md) |

## Requirements

- **Docker Engine with Compose v2** (`docker compose`, not the old
  `docker-compose`) on Linux, or **WSL2 + Docker Desktop** on Windows.
  On this WSL host the `docker` CLI comes from Docker Desktop's WSL
  integration; if it is missing from PATH, use `docker.exe` (same daemon —
  e.g. `make COMPOSE='docker.exe compose' up`; see the troubleshooting
  table in docs/operations.md).
- The Docker daemon must be running (start Docker Desktop first).
- About **1 GB RAM** free for the stack (PostgreSQL 16 + FastAPI + nginx)
  and a few GB of disk for images plus your data volume.
- No Node.js or Python needed to *run* the app — the frontend is built
  into the nginx image. You only need Node for frontend development and
  Python (venv) for the OpenAPI type generator.

## Quick install

```bash
git clone <repo-url> inventory-system
cd inventory-system
cp .env.example .env
```

Edit `.env` — at minimum set these four (they have placeholder values the
app will refuse to boot with):

```bash
# Replace the four placeholders that .env.example ships with change-me
# values -- none of these forms pass the backend's startup validation:
#   * the two DB secrets : fresh random values; letters, digits and -_.
#     only (spaces and '#' break URL interpolation)
#   * JWT_SECRET         : the 64-hex output of `openssl rand -hex 32`
#   * BOOTSTRAP_ADMIN_PASSWORD : your chosen initial admin login, 10+ chars
```

Then build and start the **production** topology (the explicit `-f` skips
`docker-compose.override.yml`, which would otherwise add the development
stack):

```bash
docker compose -f docker-compose.yml up -d --build
```

Compose brings up: `db` (PostgreSQL 16, internal network, named volume
`inventory-system_pgdata`) → one-shot `migrate` (`alembic upgrade head` +
idempotent seed of permissions, the four roles, and the bootstrap admin) →
`backend` (gunicorn/uvicorn) → `nginx` (the only published port).

Open **http://127.0.0.1:8080** (or your `NGINX_HTTP_PORT`), log in with
`BOOTSTRAP_ADMIN_USERNAME` / `BOOTSTRAP_ADMIN_PASSWORD` from `.env`, and
change the admin password when the forced change screen appears. The
bootstrap admin is created **only if the user does not already exist** —
later `up` runs never reset it.

Verify: `make health`, or open
`http://127.0.0.1:8080/api/v1/health/ready` (checks DB reachability and
that migrations are at head). Stop everything with `docker compose
-f docker-compose.yml down` — data stays in the volume.

## Configuration (`.env` variables)

All settings come from the environment (NFR-11); nothing is committed.
Defaults below are from `backend/app/core/config.py`, the Compose files,
and `.env.example`.

| Variable | Meaning | Default |
|----------|---------|---------|
| `APP_ENV` | `production` enables strict secret validation at startup; `development` (set by the compose override) relaxes it. | `production` |
| `LOG_LEVEL` | Backend log verbosity (`DEBUG`/`INFO`/`WARNING`/`ERROR`). | `INFO` |
| `APP_TIMEZONE` | Timezone timestamps are displayed in (stored UTC, NFR-09). | `Asia/Jakarta` |
| `ENABLE_DOCS` | Serve Swagger UI at `/api/v1/docs` and the raw OpenAPI JSON. Keep `false` in production. | `false` |
| `NGINX_HTTP_PORT` | Host port nginx publishes **on 127.0.0.1 only**; change it if 8080 is taken. Used by `make health` too. | `8080` |
| `POSTGRES_DB` | Database name (also the dump/restore target). | `inventory` |
| `POSTGRES_USER` | Owner/migration role. Its credentials exist only in the `migrate` and `db` containers. | `inventory` |
| `POSTGRES_PASSWORD` | Owner password. **Required.** Avoid spaces and `#` (they break URL interpolation — `a-zA-Z0-9-_.` is safe). | — (placeholder) |
| `APP_DB_USER` | Restricted API role (created by migration `0006`): DML only, no DELETE on audit/transactions, no DDL. | `inventory_app` |
| `APP_DB_PASSWORD` | Password for the above. **Required**, ≥10 chars, not the placeholder. | — (placeholder) |
| `JWT_SECRET` | HS256 signing key. **Required**: ≥32 chars, never the example value — the backend refuses to start otherwise. Generate: `openssl rand -hex 32`. | — (placeholder) |
| `ACCESS_TOKEN_TTL_MINUTES` | Access-JWT lifetime (kept in browser memory only). Range 1–240. | `15` |
| `REFRESH_TOKEN_TTL_DAYS` | Refresh-cookie session length; rotated on every use with family reuse-revoke. Range 1–90. | `7` |
| `BOOTSTRAP_ADMIN_USERNAME` | Bootstrap admin username, created at seed time **only if absent**. | `admin` |
| `BOOTSTRAP_ADMIN_PASSWORD` | Its initial password (≥10 chars). The user must change it at first login. | — (placeholder) |
| `BOOTSTRAP_ADMIN_FULL_NAME` | Display name for the bootstrap admin. | `Administrator` |
| `EXPORT_MAX_ROWS` | Excel export row cap; exceeding it returns a clear error asking for a narrower filter (FR-EXP-07). | `100000` |

`TEST_DATABASE_URL` also exists in `config.py` but is for the test harness
only (`make test` sets it for an isolated `inventory_test` DB) — do not
put it in `.env`.

## Commands

Makefile targets (canonical) and what they run under the hood. `make help`
prints the same list.

| Command | Does | Raw equivalent |
|---------|------|----------------|
| `make up` | Build + start (⚠ includes dev override when present) | `docker compose up -d --build` |
| `make down` / `make restart` / `make ps` | Stop (data kept) / restart / status | `docker compose down` / `restart` / `ps` |
| `make logs` · `make logs-backend` · `make logs-nginx` · `make logs-db` | Tail logs | `docker compose logs -f [--tail=100] [service]` |
| `make build` / `make pull` | (Re)build images / pull bases | `docker compose build` / `pull` |
| `make health` | Liveness check through nginx | `curl -fsS http://127.0.0.1:${NGINX_HTTP_PORT:-8080}/api/v1/health` |
| `make migrate` | Apply migrations to head | `docker compose run --rm migrate alembic upgrade head` |
| `make revision m="add table x"` | Autogenerate a migration (dev override mounts source) | `docker compose run --rm migrate alembic revision --autogenerate -m "add table x"` |
| `make seed` | (Re)apply reference-data seed (idempotent; never overwrites the admin) | `docker compose exec -T backend python -m app.seed` |
| `make seed-demo` | Demo inventory data | `docker compose exec -T backend python -m app.seed_demo --profile demo` |
| `make seed-volume items=5000 tx=10000` | Volume data set (NFR-02 perf) | same, `--profile volume …` |
| `make test` | Backend unit+integration suite on a throwaway `inventory_test` DB inside the compose network | `docker compose run --rm -e TEST_DATABASE_URL=… backend python -m pytest -q` |
| `make lint` / `make fmt` / `make typecheck` | ruff check / ruff format / mypy (in-container) | `docker compose exec -T backend ruff check app tests` etc. |
| `make db-shell` | psql into the running DB (the DB port is never published) | `docker compose exec db psql -U $POSTGRES_USER $POSTGRES_DB` |
| `make docs-api` | Export OpenAPI prose doc → `docs/api.md` | `docker compose run --rm -v "$PWD/docs:/out" backend python -m app.docs_export /out/api.md` |
| `make dev-frontend` | Vite dev server with hot reload on the host | `cd frontend && npm run dev` |
| `make backup` | Dump the DB to `backups/` (verifies + sha256 sidecar) | `scripts/backup.sh` |
| `make clean-backup` | Remove local `backups/*.dump` artifacts | `rm -f backups/*.dump backups/*.dump.sha256` |

Alembic always runs through the one-shot `migrate` service — it is the
only container holding owner (DDL) credentials.

## Upgrading

```bash
# 1) back up first (see docs/operations.md §1)
set -a; . ./.env; set +a
docker compose -f docker-compose.yml exec -T db pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB" > "backups/pre-upgrade-$(date +%F).dump"

# 2) get the new code and rebuild — the migrate service re-runs
#    `alembic upgrade head && python -m app.seed` on every start,
#    so schema and reference data catch up automatically
git pull
docker compose -f docker-compose.yml up -d --build

# 3) verify
docker compose -f docker-compose.yml ps        # backend + nginx "healthy"
make health
```

If a migration failed, the backend will not start (nginx reports the
stack down): read `docker compose logs migrate`, fix, and `up -d` again.
To roll back data, use the `pre-upgrade` dump per docs/operations.md §2.

## Development

Running plain `docker compose up -d --build` (or `make up`) auto-loads
`docker-compose.override.yml`, which swaps in the dev topology:

- **backend** rebuilds the `dev` target: `uvicorn --reload` with the
  source bind-mounted (`./backend:/app`), `APP_ENV=development`,
  `ENABLE_DOCS=true` (Swagger at `/api/v1/docs`), published on
  `127.0.0.1:8000` for direct API access, running as uid 1000 so tool
  caches stay writable on the mount.
- **migrate** also mounts the source, so `make revision` writes migration
  files back to your editor.
- **nginx** keeps the last production static build; for hot-reloaded UI
  run **`make dev-frontend`** (Vite on :5173, proxying `/api` to
  `127.0.0.1:8080` — point it straight at the dev backend with
  `VITE_API_TARGET=http://127.0.0.1:8000` if nginx is not up).
- **db** is *not* published to the host even in dev — Docker silently
  drops ports for containers on internal-only networks. Use
  `make db-shell` for psql and `make test` (runs pytest inside the
  compose network) for a database.

Quality gates before every commit:

```bash
make lint && make typecheck && make test          # backend (ruff, mypy, pytest)
cd frontend && npm run lint && npm run typecheck && npm test   # eslint, tsc, vitest
```

Regenerate the API contract after backend changes (types and docs are
generated from the same OpenAPI source, so they cannot drift):

```bash
make docs-api                    # docs/api.md (prose review, T-510)
cd frontend && npm run gen:api   # scripts/export_openapi.sh -> docs/openapi.json -> src/api/generated/schema.d.ts
```

`scripts/export_openapi.sh` uses the host venv (`backend/.venv`); create
it once with the command the script prints if it is missing.
`scripts/perf_check.py` exercises the list endpoints against the volume
data set (`make seed-volume`) for NFR-02 checks.

## Layout

- `backend/`  FastAPI app (Python 3.12, SQLAlchemy 2, Alembic, psycopg 3)
- `frontend/` React 18 + TypeScript + Vite (built into static files for nginx)
- `nginx/`    reverse proxy + static serving; the only published port
- `docker-compose.yml` production topology; `.override.yml` dev topology
- `docs/`     api.md (generated), openapi.json, operations.md, user-guide.md
- `scripts/`  backup.sh, restore.sh (NFR-06), export_openapi.sh, perf_check.py

## Security notes

- Binds to `127.0.0.1` only. For LAN access you must enable TLS first
  (see `REQUIREMENTS.md` §8 and open question Q2).
- Argon2id password hashing; 15-minute in-memory access JWT; rotating
  HttpOnly SameSite=Strict refresh cookie with reuse-revoke; 5-fail/15-min
  lockout; nginx rate limit 10/min/IP on `/api/v1/auth/*`, 1 MB body cap,
  CSP/nosniff/frame-DENY headers.
- No secret is committed; everything comes from `.env` (git-ignored), and
  the backend refuses to start if `JWT_SECRET` is missing, shorter than 32
  bytes, or still the example value.
- Full posture and recovery runbook: [docs/operations.md](docs/operations.md).
