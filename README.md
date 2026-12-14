# Local Inventory Management System

Web-based inventory management: items, categories, warehouses, stock in/out,
minimum-stock alerts, transaction history, Excel export, and role-based
authentication. Runs entirely on your machine via Docker Compose.

## Requirements
- Docker Desktop (with Compose v2) on Ubuntu/WSL
- The Docker daemon running (start Docker Desktop first)

## Quick start
```
cp .env.example .env      # then edit: set POSTGRES_PASSWORD, APP_DB_PASSWORD,
                          # JWT_SECRET, BOOTSTRAP_ADMIN_PASSWORD
make up                   # build images, migrate, seed, start
make health               # verify the API is up
```
Open http://127.0.0.1:8080 and log in with `BOOTSTRAP_ADMIN_USERNAME` /
`BOOTSTRAP_ADMIN_PASSWORD` from `.env`. You must change the admin password on
first login.

Generate a strong JWT secret: `openssl rand -hex 32`.

## Layout
- `backend/`  FastAPI app (Python 3.12, SQLAlchemy 2, Alembic, psycopg 3)
- `frontend/` React 18 + TypeScript + Vite (built into static files for nginx)
- `nginx/`    reverse proxy + static serving; the only published port
- `docker-compose.yml` production topology; `.override.yml` dev topology

## Common commands
| Command | Does |
|---------|------|
| `make up` / `make down` | start / stop the stack |
| `make logs-backend` | tail API logs |
| `make migrate` | apply DB migrations |
| `make revision m="..."` | autogenerate a migration |
| `make seed` | (re)apply reference-data seed |
| `make test` | run backend tests in an isolated DB |
| `make lint` / `make fmt` / `make typecheck` | code quality |
| `make health` | hit the health endpoint |
| `make db-shell` | psql into the running DB |

## Design documents
- `REQUIREMENTS.md` — architecture, DB schema, REST API, security, testing
- `TASKS.md` — phased task breakdown and status
- `CHANGELOG.md` — release notes

## Security notes
- Binds to `127.0.0.1` only. For LAN access you must enable TLS first.
- No secret is committed; everything comes from `.env` (git-ignored).
- See `REQUIREMENTS.md` §8 for the full security design.
