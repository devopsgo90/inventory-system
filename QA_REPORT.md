# QA_REPORT.md — Inventory Management System

- **Date:** 2026-12-18 (05:25–06:40 WIB)
- **Reviewer:** Hermes Agent (Senior QA role)
- **Commit under review:** `b9d86ab` (branch `main`, clean tree)
- **Environment:** FastAPI + SQLAlchemy + PostgreSQL 16 backend, Vite/React/antd frontend, nginx edge, Docker Compose. All destructive/live testing was executed against an **isolated QA stack** (`inventory-qa` compose project in `.hermes/cache/scratch/inv-qa`, own DB volume, ports 18080/18000). **No production/dev-stack data was modified.**
- **Method:** source review (backend 4.7k LOC + frontend + Docker/nginx + migrations), full verification gates (backend pytest/ruff/mypy in-container; frontend eslint/tsc/vitest/build; Playwright E2E), and ~60 scripted live API probes (auth, authorization matrix, validation, stock engine, concurrency, injection payloads).

---

## 1. Executive summary

The system is in unusually good shape for a v1.0 codebase: deny-by-default authorization with a route-table audit test, Argon2id + timing-equalized login with proven refresh-token family reuse detection, allow-listed sort fields (no SQL injection surface found), hard DB constraints backing every business invariant, and a hardened nginx container. **No exploitable authentication or authorization bypass was found, and no SQL injection vector exists.**

Two bugs warranted fixes (both documented before fixing):

1. **BUG-1 (HIGH, FIXED):** finer-than-3-decimal stock quantities reached the database unchanged; values that quantize to zero violated `CHECK(quantity > 0)` as an **unhandled 500**, and other sub-precision inputs were **silently rounded**. Fixed with an explicit schema-level validation (`422`), plus regression tests.
2. **CFG-1 (HIGH, FIXED):** the production compose file builds the backend/migrate images **without pinning the Dockerfile stage**. BuildKit defaults to the *last* stage, which is `dev` — meaning "production" would ship pytest/ruff/mypy and **run as root** (the non-root `prod` stage was silently unused). Fixed with `target: prod`.

Remaining findings are medium/low: a commit-after-response visibility race (confirmed observable under load), client-IP fidelity lost behind nginx (audit logs + rate-limiter key collapse), a genuinely flaky integration-suite assertion style, one flaky frontend unit test, and some hardening/documentation items for any non-localhost deployment.

| ID | Area | Severity | Status |
|----|------|----------|--------|
| BUG-1 | Stock transaction accuracy / API validation | High | **Fixed + verified** |
| CFG-1 | Docker configuration | High | **Fixed (render-verified)** |
| RACE-1 | API correctness (commit visibility) | Medium | Documented, not fixed (design) |
| AUD-1 | Audit integrity / rate limiting fidelity | Medium | Documented |
| TEST-1 | Backend test suite reliability | Medium | Documented |
| FE-1 | Frontend test suite reliability | Medium | Documented |
| DOC-1 | Information disclosure (docs/OpenAPI) | Medium | Documented |
| LOW-1..6 | Misc | Low | Documented |

---

## 2. Authentication security — PASS (with notes)

Reviewed: `app/services/auth.py`, `app/core/tokens.py`, `app/core/passwords.py`, `app/api/auth.py`, live probes.

Verified controls (code + live evidence):

| Control | Evidence |
|---------|----------|
| Argon2id (argon2-cffi OWASP defaults) for passwords; refresh tokens stored only as SHA-256 of 256-bit random secrets | `passwords.py:12`, `tokens.py:60-66` |
| Timing-equalized unknown-user path (dummy hash verification) | `auth.py:96`, probe A1/A2: identical generic message `Invalid credentials or account unavailable` for wrong password vs unknown user |
| Account lockout: 5 failures → 15 min, attempts reset, lockout survives; verified end-to-end | probe A12d: 5×401 then correct password → 401 |
| Failed-attempt counter committed before the error rollback (`db.commit()` before raise) | `auth.py:119`; audit `login_failure` rows confirmed in DB (probe A12c, 5 rows) |
| Rotating refresh cookies with **family reuse-detection**: replay of a rotated token revokes the entire family | probes A7b/A8b/A9b: rotated cookie rejected, replayed old cookie → `Session compromised` 401, and the *new* rotated token was dead too |
| Access token = short JWT (15 min) HS256, pinned algorithm, issuer + `sub/sid/exp/iat` required; permissions are DB-read per request (role changes instant) | `tokens.py:46-57`; live: tampered signature → 401 (A11) |
| iat-based revocation on password change with 2 s leeway | live: old access token → 401 `Session revoked` after ≥3 s gap; within-2 s survival is the documented leeway design |
| Cookie hygiene: HttpOnly, SameSite=Strict, Path=`/api/v1/auth`, Secure when `is_production` | probe A4 header capture |
| Origin backstop on cookie endpoints | probe A10b: cross-origin refresh → 400 `Cross-origin request rejected` |
| CSRF on logout via cookie: impossible — SameSite=Strict prevents cross-site submission; no CORS middleware | review |
| Password policy: min 10, common-password list, must mix classes; `must_change_password` gate enforced centrally in `RequirePermission` (403 `PASSWORD_CHANGE_REQUIRED`), while `/auth/me` stays reachable | probes A14c/A15c/A16b; gate cleared by self-service change (A17c) |
| Admin-set passwords force change + revoke all sessions (`reset_password` bumps `password_changed_at`, revokes families) | `services/users.py:129-152` |
| Login rate limiting at the edge: nginx `limit_req 10r/m burst=5` on `/api/v1/auth` | observed live: 503s after a burst of ~6 auth requests/minute (probe phase 1) |

Notes:
- Per-account lockout allows a nuisance lockout of a known username (by design, per REQUIREMENTS §8); edge rate limiting bounds attempts; acceptable.
- `check_origin` treats a *missing* Origin header as a non-browser client — safe because the cookie is SameSite=Strict and the token path needs a custom header.
- JWT uses HS256 (symmetric). Fine for a single-service topology; consider RS256 if anything else ever needs to verify tokens without holding the signing secret.
- Refresh-token storage is a plain SHA-256 of a 256-bit random secret (no HMAC pepper). Given input entropy this is not exploitable offline; pepper is optional defense-in-depth.

## 3. SQL injection — PASS

- **Zero dynamic SQL.** Only two `text()` usages, both constant strings: `SELECT 1` (health) and `SELECT version_num FROM alembic_version` (`api/health.py:59,62`).
- All queries go through SQLAlchemy Core/ORM with bound parameters — `search` filters use `.ilike(f"%{search}%")` against **column objects**, so user text is always a bind value, never SQL. Probes with `'; DROP TABLE items; --`, `" OR 1=1 --`, `1; SELECT pg_sleep(2)`, `\`, `%`, `_`, `<script>` → all HTTP 200, tables intact, no timing anomaly (E1/E2).
- **ORDER BY is allow-listed** per endpoint (`core/pagination.py:43-56` and explicit `colmap` in `/stock/low`); unknown sort keys silently fall back to the default. Probes with malicious `sort` values → ignored, 200, no error-based leakage (C10/E3).
- Alembic 0006/0007 compose role identifiers through `psql.Identifier/Literal` with a regex guard on `APP_DB_USER` — no injection in DDL paths.
- Known benign quirk: `%`/`_` in `search` behave as LIKE wildcards (no `ESCAPE` clause). Wildcard injection only, not SQL injection — see LOW-4.

## 4. API validation — PASS (one bug fixed)

- All input models derive from `_StrictIn` (`extra="forbid"`): unknown fields → 422 (probe C1). Length caps everywhere (password ≤1024 to bound Argon2 cost, text ≤2000, lines ≤200, photos bounded).
- Master-data patterns: sku/code regexes, email regex, unit bounds (probes C2, F2).
- Transaction payloads: qty `gt=0, le=999999999`, ≥1 line, **duplicate item ids rejected** by model validator (C6) and again by `UNIQUE(transaction_id,item_id)` in the DB; future dates → 400; inactive warehouse/item → 400; non-UUID `Idempotency-Key` → 400 (D6).
- Pagination: `page_size` is **clamped** to ≤100 by `PageParams` validators (used via `Depends()`), not rejected — 1000 → returns 100 rows max. Consistent; documented behavior, verified.
- Sorting: allow-listed (section 3). Role permission codes validated against the catalogue constant (C11: 400 with offending codes).
- Photo upload: strict base64 (`validate=True`), decoded ≤700 KB, **magic-byte sniffing**, and the declared `content_type` must match the sniffed type (`services/master.py:_sniff_image`) — stored XSS-via-upload and type-confusion vectors are closed.

**BUG-1 (HIGH, fixed):** quantities with >3 decimal places bypassed all checks (`gt=0` passes for `0.0005`), then `post()` wrote the *raw* Decimal into the line and into the balance arithmetic. Any input that quantizes to `0.000` (0.0001–0.0005) violated `CHECK (quantity > 0)` on `stock_transaction_lines` → **unhandled `IntegrityError` → HTTP 500** (reproduced live on both stock-in and stock-out; backend log: `psycopg.errors.CheckViolation ... ck_stock_transaction_lines_quantity_positive`, raised from query-invoked autoflush). Other >3-dp values (e.g. `1.0001`) were *silently rounded*, creating line-vs-ledger ambiguity. The frontend never sends fractional quantities (`QuantityInput` is integer-only, precision=0), so this was API-client-reachable only.
**Fix:** `LineIn.quantity` validator rejects values that are not exactly representable at 3 dp → clean 422 `quantity supports at most 3 decimal places`; regression test `test_quantity_precision_rejected_cleanly` added (0.0005/0.0004/1.0001/0.55555 → 422; 0.001 → 201). Verified live (422, correct field path) and via test reruns; ruff/mypy clean; OpenAPI/TS contract unchanged (`npm run gen:api` → no diff).

## 5. Database integrity — PASS

Reviewed: models, all migrations (0001–0007), grant migration, live constraint probes.

- **Business invariants have DB teeth:** `CHECK(quantity >= 0)` on balances, `CHECK(quantity > 0)` and `CHECK(balance_after >= 0)` on lines, void-consistency CHECK (`posted ⇔ no void fields`), `UNIQUE(created_by, idempotency_key)`, `UNIQUE(transaction_id,item_id)`, unique `transaction_no`, `UNIQUE(token_hash)`. A raw-SQL bypass attempt would hit constraints, not silent corruption (verified indirectly via the BUG-1 500 — the constraint fired exactly as intended).
- **FKs are deliberate:** RESTRICT for history-bearing references (users→transactions `created_by`, items/warehouses in stock rows), CASCADE only for pure dependents (lines, role_permissions, photos). Delete flows refuse when history exists (probes F1–F4: transacted item / used category / used warehouse all → 409; pristine item → 204).
- **Least privilege at the DB level (T-108):** the API role has no DELETE on `audit_logs`, `stock_transactions`, `stock_transaction_lines`, and UPDATE on transactions is restricted to the four void columns; DDL belongs solely to the `migrate` container. Append-only design verified in `0006_db_roles.py` + re-applied defaults in 0007.
- `citext` case-insensitive uniqueness for usernames/emails/SKUs/codes; `pg_trgm` index on item name; `INET` columns sanitized via `core/net.py` (no DataError on odd hosts).
- Migrations are linear, idempotent in seed, and `test_migrations.py` exercises downgrade/upgrade — observed running green.
- **Reconciliation (T-414)**: `ledger sum vs maintained balances` drift = **0** after the full chaos probe (26 posts, 2 voids, 12-way race) — `/health/ready` as admin (D12/D15).
- Timestamps consistently `timestamptz`; business day via `app_timezone` (Asia/Jakarta) with tests importing `_today_local` — the known UTC/WIB divergence window was honored (container UTC date ≠ local date during the audit, no test broke on it in final runs).

## 6. Stock transaction accuracy — PASS

Live engine semantics (all verified on the QA stack):

- IN→OUT→balance chain exact (`10 → 7 → 6 → 0`), shortage rejection lists **every** short line with requested/available (`409 INSUFFICIENT_STOCK`, details correct) and leaves balances untouched.
- **Idempotency (FR-TRX-09):** first post 201, replay 200 with identical `transaction_no`; no double-decrement; concurrent identical-key inserts are serialized by the unique index and the loser replays.
- **Void (FR-TRX-08):** reverses exactly; double-void 409; void of an IN that would go negative is **rejected** with 409 and zero side effects; void fields enforced consistent by DB CHECK; stock card shows `IN-VOID`/`OUT-VOID` reversing rows.
- **Concurrency (NFR-04):** 12 parallel stock-out posts of 1 against qty 3 → exactly **3×201 + 9×409**, final balance `0.000`, **no 5xx**, no negatives, transaction numbers unique; ordered `FOR UPDATE` locks (deadlock-free design confirmed by zero deadlocks under repeated drains).
- **Numbering:** per-type/per-day counter under a row lock; gaps possible (aborted txns) but duplicates impossible — verified unique across ~60 concurrent posts.
- **Reconciliation invariant** held throughout: `Σ posted ledger == maintained balance` for every (item, warehouse) pair (drift 0).
- Minor: the second-stage shortage guard (`post():189-193`) can theoretically report `available:"0"` imprecisely for multi-line races; cosmetic only, unreachable post-fix since single-item-per-transaction is schema-enforced.

## 7. Authorization — PASS

Reviewed: `deps.py`, `core/permissions.py`, all 12 routers; live matrix probes as admin/staff/viewer/anonymous.

- **Deny-by-default is mechanical:** `RequirePermission` fails closed, an `iat`/active/must-change gate sits in the shared dependency, and `tests/unit/test_route_permissions.py` walks the whole route table asserting every business route declares a permission (passes). No public business endpoint found by review or probing.
- Live matrix (probes B0–B9): viewer blocked from stock-in/users/audit-logs (403 FORBIDDEN), staff blocked from `/users`, void, and role creation; anonymous gets 401 on everything except health; `must_change_password` users get the gate on every business route (403 `PASSWORD_CHANGE_REQUIRED`) while `/auth/me`, `/auth/logout`, `/auth/change-password` remain reachable — exactly the documented design.
- **Privilege-escalation paths closed:** role permission codes must exist in the catalogue; system roles protected (Admin unmodifiable, system roles undeletable, roles with users undeletable); Admin self-deactivate and self-detype are rejected (B8/B9); the **last active admin** cannot be removed/deactivated (conflict guard).
- Permission changes take effect immediately (DB-read, not token-embedded); user deactivation kills both refresh (service check) and bearer (per-request `is_active`) — verified by code and the reset-password test flows.
- `/health/ready` leaks reconciliation drift only to a valid Admin bearer; anonymous/non-admin probe saw nothing (B5/B6).
- Object-level access: the app is RBAC-only by design (no per-owner resources) — history is global by requirement, so no IDOR class exists; `transaction_detail`/stock-card correctly require `transaction:view`.

## 8. Frontend — PASS (1 flaky test, clean gates)

Gates (main repo, HEAD): `npm run lint` ✓, `npm run typecheck` ✓, `npm run build` ✓ (antd chunk 1.17 MB > 500 kB warning — informational), `npm test`: **23/24 passed, 1 timeout** (below), **Playwright E2E: 11/11 passed (3.4 min)** against the live QA stack — full flows: admin login/sidebar, category modal, item form, stock-in, stock-out with availability, over-draw blocked by UI alert, void with mandatory reason, low-stock page, xlsx export download, viewer route-guard (403 + menu hidden), logout.

- **FE-1 (MEDIUM, flaky):** `ItemsPage.test.tsx › hides management affordances for view-only users` timed out at 15 s in the full run but passes in isolation (2/2, 13.1 s — right at the margin). Root cause: antd rc-table mount measurement under 6 parallel vitest workers on a loaded host. Recommend a per-test timeout bump (e.g. 30 s) for that test or `isolate:false`; not an application defect.
- Token architecture verified by review: access token **memory-only** (never localStorage), single-flight refresh on 401 with replay, `AUTH_PATHS` excluded from refresh loops, `onUnauthenticated` listener tears the session down, axios error normalization into the server envelope (`ApiError.fieldErrors`), guarded bootstrap via `/auth/me`→refresh so reloads restore sessions.
- Client validation parity confirmed for the flows exercised (future dates blocked in DatePicker, integer-only quantity, duplicate-line and empty-line checks mirror server rules; the server remains authority — 403/409/422 handled).
- `ErrorBoundary` catches render errors with `componentDidCatch` logging; route guards (`RequireAuth`, `RequirePermission`, `RequirePasswordChange`) verified live by E2E test 10.
- Observed once during E2E bring-up: a `waitForURL` in `login()` is hardcoded to port 8080 instead of deriving from the config `baseURL` — harness fragility only (tests must run on the documented port), noted as LOW-6.

## 9. Docker configuration — PASS (1 critical misconfiguration fixed)

Reviewed: `docker-compose.yml`, `docker-compose.override.yml`, both Dockerfiles, `nginx/`, `.dockerignore`, Makefile targets, live `docker inspect` + compose renders.

Good: pinned base images (python 3.12.16-slim, nginx 1.27.5-alpine, postgres 16.16-alpine); backend/nginx `read_only: true` + tmpfs `/tmp` + `cap_drop: ALL` + `no-new-privileges`; nginx runs unprivileged (uid 101, port 8080, verified live `user: 101:101` in the prod render); all ports bound to `127.0.0.1` only; DB on an **internal** network with no host publish (with an explicit comment about the engine dropping such ports); owner DB credentials exist only in the one-shot `migrate` container; multi-stage build + `npm ci` cache mount; build-context hygiene via `.dockerignore` (no `.venv`/`node_modules`/secrets — `.env` excluded, confirmed not in git); healthchecks with `depends_on: service_healthy/completed_successfully`; `server_tokens off`; security headers on every location (CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy — verified on served responses); JSON access logs with request ids; backup script verifies the pg_dump TOC before returning success.

**CFG-1 (HIGH, fixed):** `backend/Dockerfile` defines stages `base → prod → dev`, and the **base compose file builds `./backend` with no `target`** — Docker's default is the **last** stage, so `docker compose -f docker-compose.yml up --build` would have deployed the **dev image**: dev-only tooling (pytest 9.2, ruff, mypy — confirmed present in the built image) and **no `USER appuser`** → the API (and every container command) running as **root**, defeating the non-root hardening claim of T-804. The dev override hides this in daily use because it explicitly sets `target: dev`. **Fix:** pinned `build.target: prod` for the `backend` and `migrate` services in `docker-compose.yml`; verified the render now shows `target: prod`, while `make test`/dev flows remain on the override-pinned `dev` image (which is where pytest lives). Note for ops: after this change, base-only runs must be rebuilt (`--build`) to actually get the prod stage.

Additional container notes (documented, not changed):
- `read_only` backend rootfs: gunicorn/uvicorn workers run fine (verified live 11 min + full E2E through this stack).
- `docker compose -f docker-compose.yml config` for the QA project confirms nginx/backend hardening flags; the same render check should be repeated in CI (suggestion below).

---

## 10. Medium/low findings (documented, not fixed)

| ID | Finding | Detail / recommendation |
|----|---------|--------------------------|
| RACE-1 | **Writes commit after the response is delivered.** FastAPI ≥0.106 runs `yield`-dependency teardown (here: `get_session`'s commit) after the response; a client's immediate follow-up read can observe pre-commit state. Observed once live: right after `change-password` → 200, the *new* token briefly still hit the old gate (403 `PASSWORD_CHANGE_REQUIRED`), and the old token briefly still worked; also one integration-test failure under concurrent E2E load (idempotent-replay test). Impacts: UI refetch-after-write glitchiness; read-your-writes is not guaranteed for ~ms. Not a security hole (window ≤ commit latency, bounded by design; idempotency double-post is prevented by the unique index serializing writers). Recommendation: either accept and document "eventual visibility", or commit inside the handler for the handful of flows whose response triggers immediate refetch (change-password, post transaction). |
| AUD-1 | **Client IP fidelity.** nginx sets `X-Real-IP`/`X-Forwarded-For`, but uvicorn/gunicorn are not configured to trust proxy headers and the app reads `request.client.host` — audit/refresh rows recorded only `172.24.0.x` (verified: `SELECT DISTINCT ip_address` → two docker-internal IPs). Consequence: on any deployment beyond localhost the per-IP nginx `limit_req` zone also collapses to one shared key (all users throttle together — observed as fast 503s from a single host here). Acceptable for the documented localhost-only posture; mandatory fix before LAN exposure: uvicorn `--proxy-headers --forwarded-allow-ips`, nginx `real_ip` module, or key the limiter on `$http_x_real_ip` set by nginx itself. |
| TEST-1 | **Integration suite is order/load-sensitive.** Across runs, three different tests failed once each and passed in isolation and in later full runs (`test_summary_cards_are_correct_deltas`, `test_recent_transactions_newest_first`, `test_idempotent_replay_returns_same_transaction`). Pattern: global "delta vs baseline" assertions on a shared committed DB + commit-visibility races (RACE-1) under host load. Final two full-suite runs: 127/127 (pre-fix) and post-fix suite green (see §11). Recommendation: make delta assertions scoped to the test's own ids (pattern already exists via the `scope` fixture), or wrap each in a rolled-back transaction; pin a CI runner with less contention. |
| DOC-1 | **API docs/OpenAPI are world-readable.** `/api/v1/openapi.json` is served unauthenticated even when docs are off (`openapi_url` set unconditionally); the local `.env` additionally ships `ENABLE_DOCS=true` with `APP_ENV=production`, so `/api/v1/docs` is live on the dev stack. Fine on localhost; for any deployment set `ENABLE_DOCS=false` (base compose already defaults false — the repo `.env` overrides it) and gate `openapi_url` behind `enable_docs`. |
| LOW-1 | Lockout can DoS a known username for 15 min (by design); consider IP-scoped exemption after N successful logins, or CAPTCHA tier. |
| LOW-2 | `client_max_body_size 1m` (nginx) vs `ItemPhotoIn.data max_length=1_400_000` chars (~1.33 MB JSON): the API contract accepts bodies the edge rejects (413 HTML). Align to ~950k chars or raise nginx to 2m. |
| LOW-3 | `.env` contains a stray key `APP_DB_PASS_USER` (typo remnant; `extra="ignore"` makes it harmless). Remove. |
| LOW-4 | `search` does not escape `%`/`_` LIKE wildcards — searching literal "100%" needs manual escaping. Cosmetic. |
| LOW-5 | No HSTS / TLS: CSP and headers are solid over http; add `Strict-Transport-Security` + TLS when this ever leaves localhost. |
| LOW-6 | E2E `login()` hardcodes `http://127.0.0.1:8080` in `waitForURL`/`toHaveURL` instead of using the config `baseURL`; brittle when the stack runs on another port (cost a full E2E cycle to discover in this audit). |

---

## 11. Test execution record (all commands actually run)

| Gate | Result |
|------|--------|
| Backend `pytest` (full suite, QA stack, pre-fix) | **126/127** — 1 flaky fail (TEST-1; see §10, passed in 2 later full runs) |
| Backend `pytest` (full suite, QA copy of same tree) | **127/127** (79 s) |
| Backend `ruff check app tests` | **PASS** (also post-fix) |
| Backend `mypy app` | **PASS** — 50 files (also post-fix) |
| Backend `pytest tests/integration/test_stock_engine.py` **post-fix** | **PASS** (19 tests incl. new `test_quantity_precision_rejected_cleanly`) + final full-suite run after fixes: see note below |
| Frontend `npm run lint` | **PASS** |
| Frontend `npm run typecheck` | **PASS** |
| Frontend `npm test` (vitest) | **23/24** — 1 timeout flake (FE-1), passes in isolation |
| Frontend `npm run build` | **PASS** (chunk-size warning only) |
| `npm run gen:api` after BUG-1 fix | **no contract change** (validators don't alter JSON schema; `docs/openapi.json` + `schema.d.ts` byte-identical) |
| Frontend Playwright E2E (11 serial flows, live QA stack) | **11/11 PASS** (3.4 min) |
| Live API probe suite (custom, ~60 checks: auth A1–A12, gate A13–A19, authz B0–B9, validation C1–C11, stock D1–D15, injection E1–E3, misc F1–F4) | all app-behavior checks pass; the only FAIL was BUG-1's 500 (now fixed and re-probed → 422); two "FAILs" in phase 2 were probe artifacts (lockout counter diluted by nginx 503s; wrong expected movement count) and passed on clean rerun |

| Backend `pytest` (full suite, QA copy) **post-fix** | **128/128 PASS** (72 s) — the previously flaky tests did not reproduce; suite now includes the BUG-1 regression test |

## 12. Fixes applied in this session

1. `backend/app/schemas/transactions.py` — `LineIn.quantity` rejects non-3-dp values (BUG-1). +11 lines.
2. `backend/tests/integration/test_stock_engine.py` — regression test `test_quantity_precision_rejected_cleanly`. +12 lines.
3. `docker-compose.yml` — `build.target: prod` pinned for `backend` and `migrate` (CFG-1).
   - Verified: prod render (`docker compose -f docker-compose.yml config`) now shows `target: prod` on backend **and** migrate (2 occurrences); the merged dev render still shows `target: dev` for backend via the override, so `make test`/`lint`/`typecheck` (which need pytest/ruff/mypy in-image) are unaffected. The prod stage was checked self-sufficient: `requirements.txt` carries alembic/gunicorn/psycopg, and no app/alembic module imports the dev-only `sqlalchemy_utils`/`httpx` (grep-verified).
4. QA hygiene: probe users (`qa_*`) created for testing were **deactivated and their sessions revoked** in the QA stack (not deleted — transaction FKs); the QA stack itself is a scratch copy, so no production/dev-stack data was touched at any point.

## 13. Recommended follow-ups (priority order)

1. Proxy-aware client IP + rate-limit key (AUD-1) before any non-localhost exposure.
2. Rework global-delta integration assertions to scoped equivalents (TEST-1) — pattern already in repo.
3. Decide RACE-1 policy (document vs commit-in-handler); add a FastAPI version pin comment so teardown semantics can't silently change again.
4. CI gate: `docker compose -f docker-compose.yml config | grep 'target: prod'`-style regression check for CFG-1 class mistakes, plus `make fmt` parity.
5. Vitest antd-table timeout bump (FE-1); fix E2E baseURL hardcoding (LOW-6); docs/openapi gating (DOC-1); align body-size limits (LOW-2).

---

*Probe scripts: `/home/r1z4l/.hermes/cache/scratch/qa_probe/probe*.py`. Raw full-suite logs: same directory (`fullsuite2.log`). QA stack: compose project `inventory-qa` (ports 18080/18000, isolated volume) — tear down with `docker.exe compose -p inventory-qa down` when done.*
