# DEPLOYMENT.md — Inventory Management System

Audience: operators deploying the local (localhost-only) production-topology stack with Docker Compose.
Validated end-to-end on 2026-12-18 against commit `b9d86ab` + QA fixes (see `QA_REPORT.md`).

## 1. Artifact map (what the requirements map to in this repo)

| Requirement | File | Notes |
|---|---|---|
| Backend Dockerfile | `backend/Dockerfile` | Multi-stage: `base` → `prod` (non-root `appuser` uid 10001, gunicorn) and `base` → `dev` (uvicorn + test tooling, host-mount). Pinned `python:3.12.16-slim`, `pip install` from `requirements.txt`. |
| Frontend Dockerfile | `nginx/Dockerfile` | Multi-stage: `node:22.24.0-alpine` runs `npm ci && npm run build`, output baked into `nginx:1.27.5-alpine`. One image serves the SPA **and** reverse-proxies the API — the standard SPA+API pattern; there is intentionally no separate frontend container. |
| Orchestration | `docker-compose.yml` (prod) + `docker-compose.override.yml` (dev) | Compose auto-merges both. **A production deploy must use the base file only** (`-f docker-compose.yml`). Both backend/migrate services pin `build.target: prod` (QA fix CFG-1: default would otherwise build the last stage, `dev`, and run as root). |
| PostgreSQL persistent volume | named volume `pgdata` → `inventory-system_pgdata`, mounted at `/var/lib/postgresql/data` | Never removed by any documented command. `make down` / `docker compose down` (without `-v`) keep it; **never run `down -v`**. |
| Health checks | compose: `db` (`pg_isready`), `backend` (`GET /api/v1/health` in-container), `nginx` (`wget /`); app-level: `GET /api/v1/health` (liveness) and `GET /api/v1/health/ready` (DB + Alembic head + admin-only reconciliation drift) | `depends_on` gates: backend waits for db healthy + migrate completed; nginx waits for backend healthy. |
| Nginx configuration | `nginx/nginx.conf` + `nginx/snippets/{proxy-api,security-headers}.conf` | Security headers incl. CSP, `server_tokens off`, JSON access log with `$request_id`, `client_max_body_size 1m`, `limit_req 10r/m burst=5` on `/api/v1/auth`, immutable caching for `/assets/`, `no-store` on API, SPA fallback. Unprivileged (uid 101, port 8080), read-only rootfs, temps on tmpfs. |
| Environment configuration | `.env` (gitignored) from `.env.example` | All secrets via env: `POSTGRES_*`, `APP_DB_*` (restricted API role, created by migration 0006 — no DELETE on audit/transactions, DDL impossible), `JWT_SECRET` (≥32 chars, placeholders rejected at startup when `APP_ENV=production`), `BOOTSTRAP_ADMIN_*`, TTLs, `APP_TIMEZONE`. The owner DB password exists only in the one-shot `migrate` container. |

## 2. Deploy

```bash
cd ~/projects/inventory-system
cp .env.example .env            # then fill secrets: openssl rand -hex 32 for JWT_SECRET
docker compose -f docker-compose.yml up -d --build
```

Expect: `migrate` exits 0 after `alembic upgrade head && python -m app.seed`; `db`, `backend`, `nginx` end `Up (healthy)`; only `127.0.0.1:8080` is published.

Dev-mode (hot reload, docs on, tests in-container): plain `docker compose up -d` — the override switches backend to the `dev` target with a live source mount, publishes `127.0.0.1:8000`, and runs as the host uid.

## 3. Verify (all commands below were run successfully on 2026-12-18)

```bash
docker compose -f docker-compose.yml ps                    # 3 services Up (healthy), migrate Exited (0)
curl -fsS http://127.0.0.1:8080/api/v1/health              # {"status":"ok"}
curl -fsS http://127.0.0.1:8080/api/v1/health/ready        # {"status":"ready","database":"ok","migrations":"0007_item_photos"}
curl -sI http://127.0.0.1:8080/ | grep -i content-security # CSP present on SPA and API responses
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/api/v1/items   # 401 unauthenticated
docker compose -f docker-compose.yml exec -T backend id    # uid=10001(appuser)
docker compose -f docker-compose.yml exec -T backend sh -c 'command -v pytest || echo prod-stage-ok'
```

Authenticated smoke: `POST /api/v1/auth/login` → 200 with `access_token` + `Set-Cookie: refresh_token … HttpOnly; SameSite=strict; Path=/api/v1/auth`; then `/auth/me`, `/items`, `/transactions`, `/dashboard/summary` → 200; `POST /auth/logout` → 204. Business rules spot-check: `stock-in` quantity `0.0005` → 422 (QA BUG-1 fix), `1.234` → 201.

Data persistence: the existing volume survived the full container recreation — 5,077 items and 10,133 transactions from prior sessions were immediately visible through the freshly built prod stack.

## 4. Operations

- Logs: `make logs` / `make logs-backend` / `make logs-nginx`.
- DB shell (host has no direct port): `make db-shell` (psql in-container).
- Backup: `make backup` → `scripts/backup.sh` writes a verified custom-format dump to `backups/` (TOC-checked); restore via `scripts/restore.sh`. Nothing here drops volumes.
- Migrations: applied automatically by the `migrate` one-shot on every `up`; manual: `make migrate`.
- Known host quirks (WSL + Docker Desktop): the Windows CLI is `docker.exe`; first `curl` after `up` may need a few seconds for localhost port-forwarding; if nginx crash-loops with “host not found in upstream”, `docker compose -f docker-compose.yml up -d --force-recreate nginx`.
- If `compose ps` shows the db under a hashed name (orphan from an unclean WSL restart), that is the same canonical `inventory-system_pgdata` volume — compose reuses it; resolve names from `docker ps`, never `down -v`.

## 5. Hardening status (current)

Done: non-root + read-only + cap-drop on all long-running containers, no-new-privileges, internal-only DB network, owner credentials isolated to `migrate`, edge rate limiting, full security header set, pinned image versions, `validate_secrets()` fail-fast in production.
Before any exposure beyond `127.0.0.1` (tracked in `QA_REPORT.md` AUD-1/DOC-1/LOW-5): trust `X-Real-IP` in the app (`--proxy-headers`), add TLS + HSTS, set `ENABLE_DOCS=false`, and revisit the OpenAPI public route.
