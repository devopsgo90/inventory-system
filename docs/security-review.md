# Security review — Phase 8 (T-802)

Review of the implementation against REQUIREMENTS.md §8, performed
2026-12-16 on the shipped Phase-7 stack. Every control was verified
against code and/or exercised live; nothing below is aspirational.

## Authentication and sessions

| Control (§8) | Evidence |
|---|---|
| Argon2id hashing, min length 10, common-password list | `backend/app/core/passwords.py`; unit tests `tests/unit/test_passwords.py` |
| Access JWT HS256 15 min, memory-only | `core/config.py` `access_token_ttl_minutes=15`; frontend `api/client.ts` keeps token in module scope, never storage (asserted in `client.test.ts`) |
| Permissions read from DB per request | `api/deps.py` loads role→permissions on every request; role-change effect covered by integration tests |
| Refresh: 256-bit random, 7 days, HttpOnly, SameSite=Strict, path `/api/v1/auth`, `Secure` in production, hash-only storage, rotation + family reuse-revoke | `services/auth.py`, `core/tokens.py`; `tests/integration/test_auth.py` rotation/reuse-revoke cases |
| Lockout 5/15 min, uniform unknown-user timing (dummy hash) | `services/auth.py:login`; integration lockout test |
| nginx rate limit 10 r/min/IP on `/api/v1/auth/*` | `nginx/nginx.conf` `limit_req_zone auth … rate=10r/m` on the auth location, burst=5 |

Live check (this review): repeated wrong-password logins accumulate
`failed_login_attempts` and return the same generic
`UNAUTHENTICATED` envelope; `update users set failed_login_attempts=0`
unlocks.

## Authorisation

- Every non-public route declares a permission dependency — enforced by
  a test that walks the route table: `tests/unit/test_route_permissions.py`.
- Deny-by-default: unknown permission → 403 (`core/permissions.py`,
  integration 403 cases).
- Frontend gating mirrors the backend catalogue only for UX
  (`can()` + `RequirePermission`); backend remains the authority.

## Input / output

- All request bodies are `_StrictIn` (extra="forbid") with explicit
  length/range limits; query params bounded (`max_length`, `gt=0`,
  patterns) — integration validation tests per module.
- SQLAlchemy bound parameters only; sorting goes through per-endpoint
  allow-lists (`apply_sort`; no sort string reaches SQL raw).
- Excel exports: apostrophe-prefix sanitising for `= + - @`, verified by
  reopen-and-assert tests (`test_exports.py`), row cap 100 000 → 400.
- Frontend renders no HTML injection surface: zero
  `dangerouslySetInnerHTML`/`innerHTML`/`eval` in `frontend/src`
  (grep at review time).

## CSRF

- Mutating endpoints require `Authorization: Bearer` (cross-site forms
  cannot set it); cookie-only `/auth/refresh`, `/auth/logout` do
  SameSite=Strict **plus** `check_origin()` (`services/auth.py:143`,
  covered by unit tests).

## Transport / headers (verified live on the running container)

`curl -I http://127.0.0.1:8080/` returns CSP (`default-src 'self'`),
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: same-origin`, `Permissions-Policy`; `server_tokens off`;
`client_max_body_size 1m`. Published ports: 8080 only, bound to
127.0.0.1 (backend 8000 only exists in the dev override, also
loopback). TLS prerequisite for LAN exposure is documented
(`docs/operations.md`, §10 Q2).

## Secrets and configuration

- `.env` git-ignored, `.env.example` lists every variable with no real
  values (checked against `config.py` fields).
- Backend refuses to start with missing/short (<32) placeholder
  `JWT_SECRET` (`core/config.py` startup guard + unit test).
- Bootstrap admin created once, `must_change_password=true`
  (`app/seed.py`).

## Containers and database (verified via `docker inspect` on prod config)

- backend: `USER appuser` (uid 10001), `read_only: true`,
  `cap_drop: [ALL]`, `no-new-privileges`, tmpfs for scratch.
- nginx (hardened this phase): non-root `user: 101:101`, `read_only:
  true`, `cap_drop: [ALL]`, `no-new-privileges`, all writable paths on
  `/tmp` tmpfs, logs to stdout/stderr.
- images pinned: postgres 16.16-alpine, python 3.12.16-slim,
  node 22.24.0-alpine, nginx 1.27.5-alpine.
- db has no published host port; reachable only on the internal network
  (engine note on internal nets in `docker-compose.override.yml`).
- Migrations run under the owner role (`migrate` service); the
  application connects as `inventory_app` with DML grants only
  (migration 0006).

## Logging and audit

- Request logging redacts `password/token/authorization/cookie/secret/
  refresh_token` keys (`core/logging.py`).
- Security events (login ±, logout, password change/reset, token reuse,
  all master-data and transaction mutations) land in `audit_logs`
  (FR-AUD-01, integration-covered; the UI audit screen shows them).

## Findings and actions taken during this review

1. **nginx ran as root, writable rootfs, no cap_drop** (§8 violation) →
   fixed: unprivileged+read-only service with tmpfs `/tmp`, conf moved
   pid/temp/log paths accordingly; verified live.
2. Images floated on major tags → pinned to exact patch versions.
3. `Secure` cookie flag is tied to `APP_ENV=production` rather than the
   actual request scheme; acceptable for a 127.0.0.1-only deployment,
   and any LAN/TLS rollout is documented as requiring production mode.
4. No XSS sinks, no raw SQL paths, no secret logging found.
