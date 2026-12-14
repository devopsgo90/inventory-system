# REQUIREMENTS — Local Inventory Management System

Status: DRAFT v1.0 — awaiting approval. No implementation has started.

Contents
1. Scope and assumptions
2. Functional requirements
3. Non-functional requirements
4. System architecture
5. Database schema (PostgreSQL)
6. REST API
7. Frontend modules
8. Security design
9. Testing strategy
10. Open questions (need a decision before implementation)

---

## 1. Scope and assumptions

### 1.1 In scope
A web application, run locally with Docker Compose, for tracking items and
their quantities across one or more warehouses, with authenticated users,
role-based permissions, low-stock alerts, a full transaction history, and
Excel export.

### 1.2 Out of scope for v1
- Warehouse-to-warehouse transfer as a single document (can be done as
  Stock Out + Stock In; a dedicated transfer is a v2 candidate)
- Stock opname / adjustment documents
- Purchase orders, sales orders, supplier and customer master data
- Costing and valuation (FIFO/average), multi-currency
- Barcode scanning hardware integration, label printing
- Email/WhatsApp notifications (alerts are in-app only)
- Multi-tenant / multi-company

### 1.3 Assumptions (see section 10 for the ones that need confirmation)
- A1. Single organisation, tens of concurrent users at most, up to roughly
  50,000 items and a few million transaction lines.
- A2. Accessed from the host machine only (bound to 127.0.0.1). LAN access
  would require TLS and is treated as an open question.
- A3. Stock can never go negative.
- A4. Posted transactions are immutable. Corrections are made by voiding,
  which posts a reversing movement; nothing is edited or deleted.
- A5. Minimum stock is defined per item and compared with the item's total
  quantity across all active warehouses.
- A6. Quantities allow up to 3 decimal places (kg, litre, metre).
- A7. Unit of measure is a free-text field on the item (no unit conversion).

---

## 2. Functional requirements

Priority: M = must have for v1, S = should have, C = could have.

### 2.1 Authentication (FR-AUTH)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-AUTH-01 | Log in with username and password | M |
| FR-AUTH-02 | Log out; the session is revoked server-side | M |
| FR-AUTH-03 | Session survives a page reload without re-entering the password, until the refresh session expires | M |
| FR-AUTH-04 | A user can change their own password (current password required) | M |
| FR-AUTH-05 | Account is locked temporarily after repeated failed logins | M |
| FR-AUTH-06 | First admin account is created from environment variables at first start and must change its password on first login | M |
| FR-AUTH-07 | An admin can reset another user's password; the user must change it at next login | M |
| FR-AUTH-08 | Changing or resetting a password revokes all of that user's sessions | M |

### 2.2 Users and roles (FR-USER, FR-ROLE)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-USER-01 | Create, view, edit, activate, deactivate users | M |
| FR-USER-02 | Each user has exactly one role | M |
| FR-USER-03 | Users are never hard-deleted (history must keep its author) | M |
| FR-USER-04 | A user cannot deactivate themselves or remove their own admin role; the last active admin cannot be deactivated | M |
| FR-ROLE-01 | Four built-in roles are seeded: Admin, Manager, Staff, Viewer | M |
| FR-ROLE-02 | Permissions are a fixed list defined by the application; roles are sets of permissions | M |
| FR-ROLE-03 | An admin can create custom roles and edit the permissions of any role except Admin | S |
| FR-ROLE-04 | A role that still has users cannot be deleted | S |

Default permission matrix:

| Permission | Admin | Manager | Staff | Viewer |
|------------|:-----:|:-------:|:-----:|:------:|
| dashboard:view | x | x | x | x |
| item:view | x | x | x | x |
| item:manage | x | x | | |
| category:view | x | x | x | x |
| category:manage | x | x | | |
| warehouse:view | x | x | x | x |
| warehouse:manage | x | x | | |
| stock:view | x | x | x | x |
| stock_in:create | x | x | x | |
| stock_out:create | x | x | x | |
| transaction:view | x | x | x | x |
| transaction:void | x | x | | |
| report:export | x | x | x | x |
| user:manage | x | | | |
| role:manage | x | | | |
| audit:view | x | | | |

### 2.3 Categories (FR-CAT)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-CAT-01 | Create, view, edit categories (unique code and name) | M |
| FR-CAT-02 | Deactivate a category; it stays on existing items but cannot be chosen for new ones | M |
| FR-CAT-03 | Delete a category only if no item references it | M |

### 2.4 Warehouses (FR-WH)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-WH-01 | Create, view, edit warehouses (unique code, name, address) | M |
| FR-WH-02 | Deactivate a warehouse; no new transactions can be posted to it | M |
| FR-WH-03 | Delete a warehouse only if it has no transactions and no stock | M |
| FR-WH-04 | View current stock of a warehouse | M |

### 2.5 Master item (FR-ITEM)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-ITEM-01 | Create, view, edit items: SKU (unique), name, description, category, unit, minimum stock, optional barcode | M |
| FR-ITEM-02 | List with server-side pagination, sorting, search (SKU/name/barcode), filter by category, active flag, low-stock flag | M |
| FR-ITEM-03 | Item detail shows stock per warehouse and recent movements | M |
| FR-ITEM-04 | Deactivate an item; it cannot be used in new transactions | M |
| FR-ITEM-05 | Delete an item only if it has no transactions | M |
| FR-ITEM-06 | SKU cannot be changed once the item has transactions | S |
| FR-ITEM-07 | Bulk import items from an Excel template | C |

### 2.6 Stock In / Stock Out (FR-TRX)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-TRX-01 | A transaction has a header (type, warehouse, date, reference number, supplier or recipient name, notes) and one or more lines (item, quantity, note) | M |
| FR-TRX-02 | Transaction number is generated by the system, unique, and readable: IN-YYYYMMDD-NNNN / OUT-YYYYMMDD-NNNN | M |
| FR-TRX-03 | Posting is atomic: every line is applied or none is | M |
| FR-TRX-04 | Stock Out is rejected if any line exceeds available stock in that warehouse; the error names the item and the available quantity | M |
| FR-TRX-05 | Quantity must be greater than zero; an item may appear only once per transaction | M |
| FR-TRX-06 | Transaction date may be in the past but not in the future | M |
| FR-TRX-07 | Each line records the resulting balance of that item in that warehouse | M |
| FR-TRX-08 | A posted transaction can be voided with a mandatory reason; voiding reverses its stock effect and is rejected if that would make stock negative | M |
| FR-TRX-09 | Retrying the same submission (double click, network retry) must not create a duplicate transaction | M |
| FR-TRX-10 | The form shows the current available stock of the chosen item in the chosen warehouse | S |

### 2.7 Transaction history (FR-HIST)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-HIST-01 | List transactions with pagination, filter by type, warehouse, date range, status, creator, and search by transaction or reference number | M |
| FR-HIST-02 | View a transaction with all lines, author, timestamps, and void details | M |
| FR-HIST-03 | Stock card: per item (optionally per warehouse) chronological movements with running balance | M |

### 2.8 Minimum stock alert (FR-ALERT)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-ALERT-01 | An item is "low" when total stock <= minimum stock and minimum stock > 0; "out of stock" when total stock = 0 | M |
| FR-ALERT-02 | Low-stock list page with shortage quantity, sortable and filterable by category | M |
| FR-ALERT-03 | Badge with the low-stock count in the navigation, refreshed periodically and after every posting | M |
| FR-ALERT-04 | Low-stock status is computed from live data; there is no separate alert state to drift out of sync | M |

### 2.9 Dashboard (FR-DASH)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-DASH-01 | Summary cards: active items, warehouses, low-stock items, out-of-stock items, transactions today (in/out) | M |
| FR-DASH-02 | Chart of stock-in vs stock-out quantity per day for the last 30 days | M |
| FR-DASH-03 | Latest 10 transactions | M |
| FR-DASH-04 | Top 10 low-stock items | M |
| FR-DASH-05 | Stock distribution per warehouse and per category | S |

### 2.10 Excel export (FR-EXP)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-EXP-01 | Export item master (.xlsx) honouring the current list filters | M |
| FR-EXP-02 | Export current stock (item x warehouse) | M |
| FR-EXP-03 | Export transaction history (one row per line) for a date range | M |
| FR-EXP-04 | Export low-stock list | M |
| FR-EXP-05 | Export stock card of one item | S |
| FR-EXP-06 | Files have a header row, frozen header, typed cells (numbers, dates), and the generation time and user in the file | M |
| FR-EXP-07 | Exports are capped (default 100,000 rows); exceeding the cap returns a clear error asking for a narrower filter | M |

### 2.11 Audit (FR-AUD)
| ID | Requirement | Pri |
|----|-------------|-----|
| FR-AUD-01 | Record who did what and when for: login success/failure, logout, password change/reset, and create/update/deactivate/delete of users, roles, items, categories, warehouses, and post/void of transactions | M |
| FR-AUD-02 | Admin can browse the audit log with filters | S |

---

## 3. Non-functional requirements

| ID | Requirement |
|----|-------------|
| NFR-01 Deployment | `docker compose up -d` brings the whole system up from a clean clone plus a filled `.env`. |
| NFR-02 Performance | List endpoints p95 < 500 ms at 50,000 items / 1,000,000 transaction lines. Posting a 50-line transaction < 1 s. |
| NFR-03 Integrity | Stock quantity always equals the sum of non-voided movements. Enforced by transactions, row locks, and CHECK constraints; verified by a reconciliation test. |
| NFR-04 Concurrency | Two simultaneous Stock Outs for the same item can never oversell. |
| NFR-05 Security | See section 8. |
| NFR-06 Durability | Named Docker volume for PostgreSQL data; documented backup and restore scripts (pg_dump). |
| NFR-07 Observability | Structured JSON logs to stdout with a request ID; `/api/v1/health` (liveness) and `/api/v1/health/ready` (checks DB). Container healthchecks. |
| NFR-08 Maintainability | Type-hinted Python, TypeScript frontend, linters and formatters enforced, migrations for every schema change, API documented through OpenAPI. |
| NFR-09 Time | Stored as `timestamptz` in UTC; displayed in the configured timezone (default Asia/Jakarta). |
| NFR-10 Usability | Works on desktop browsers at 1280 px and wider; usable on a tablet. Current Chrome, Edge, Firefox. |
| NFR-11 Configuration | All secrets and environment-specific values come from environment variables; no secret is committed. |

---

## 4. System architecture

### 4.1 Containers

    Browser
       |  http://127.0.0.1:8080
       v
    +------------------------------------------------------+
    | nginx  (only container with a published port)        |
    |  - serves the built React app (static files)         |
    |  - proxies /api/ to backend:8000                     |
    |  - security headers, gzip, rate limit on /api/v1/auth|
    +---------------------------+--------------------------+
                                |  network: frontend_net
                                v
    +------------------------------------------------------+
    | backend  (FastAPI, gunicorn + uvicorn workers)       |
    |  - REST API /api/v1                                  |
    |  - runs as non-root, read-only root filesystem       |
    +---------------------------+--------------------------+
                                |  network: backend_net (internal)
                                v
    +------------------------------------------------------+
    | db  (PostgreSQL 16)  volume: pgdata                  |
    |  - no published port                                 |
    +------------------------------------------------------+

    migrate (one-shot): runs `alembic upgrade head` and the seed, then exits.
    backend starts only after migrate completes successfully.

- nginx is on `frontend_net`; backend is on both networks; db is only on
  `backend_net`, which is declared `internal: true`.
- The React app is built in a multi-stage Dockerfile and copied into the
  nginx image, so there is no Node process in production.
- Frontend and API share one origin, so CORS stays disabled.
- A `docker-compose.override.yml` for development adds hot reload (Vite dev
  server, uvicorn --reload) and publishes the DB port on 127.0.0.1 only.

### 4.2 Technology choices

| Layer | Choice | Reason |
|-------|--------|--------|
| Backend framework | FastAPI, Python 3.12 | Given; automatic OpenAPI docs |
| ORM | SQLAlchemy 2.0 (sync) + psycopg 3 | Simple, well understood transaction and locking semantics; load is small enough that async DB access adds complexity without benefit |
| Migrations | Alembic | Given requirement |
| Validation / settings | Pydantic v2, pydantic-settings | Typed request/response and env config |
| Password hashing | Argon2id (argon2-cffi) | Current OWASP recommendation |
| Tokens | PyJWT (HS256) | Small, maintained |
| Excel | openpyxl in write-only mode | Constant memory for large exports |
| Server | gunicorn with uvicorn workers | Process supervision, graceful restarts |
| Backend tests | pytest, httpx TestClient, real PostgreSQL | Locking and constraints must be tested on the real engine |
| Lint / format | ruff, mypy | |
| Frontend | React 18, TypeScript, Vite | Given; typed, fast build |
| UI kit | Ant Design 5 | Mature tables, forms, and layout for admin screens |
| Server state | TanStack Query | Caching, invalidation, retries |
| Forms | React Hook Form + Zod | Validation mirrors backend rules |
| Routing | React Router 6 | |
| HTTP | Axios with interceptors | Token attach and single-flight refresh |
| Charts | Recharts | |
| Frontend tests | Vitest, React Testing Library; Playwright for end-to-end | |

### 4.3 Backend layering

    api (routers)  ->  services (business rules, transactions)  ->  repositories (queries)  ->  models
         |                         |
      schemas (Pydantic)       core (config, security, permissions, errors, logging)

Rules:
- Routers contain no business logic and no queries.
- A service method owns one database transaction (unit of work).
- All stock mutations go through a single `StockService`; nothing else
  writes to `stock_levels`.

### 4.4 Repository layout

    inventory-system/
      docker-compose.yml
      docker-compose.override.yml      (development)
      .env.example
      .gitignore
      PROJECT_CONTEXT.md  REQUIREMENTS.md  TASKS.md  CHANGELOG.md  README.md
      nginx/
        Dockerfile                     (builds frontend, then nginx image)
        nginx.conf
      backend/
        Dockerfile
        pyproject.toml
        alembic.ini
        alembic/versions/
        app/
          main.py
          core/        config.py security.py permissions.py errors.py logging.py
          db/          session.py base.py
          models/      user.py role.py item.py category.py warehouse.py stock.py audit.py
          schemas/
          repositories/
          services/    auth.py users.py roles.py items.py categories.py warehouses.py
                       stock.py dashboard.py export.py audit.py
          api/v1/      auth.py users.py roles.py items.py categories.py warehouses.py
                       stock.py transactions.py dashboard.py exports.py audit.py health.py
          seed.py
        tests/         unit/ integration/
      frontend/
        package.json  vite.config.ts  tsconfig.json
        src/
          app/         router, providers, layout
          api/         client, generated types
          features/    auth dashboard items categories warehouses stock-in stock-out
                       transactions alerts users roles audit
          components/  shared UI
          hooks/  lib/
        e2e/
      scripts/         backup.sh restore.sh
      docs/            api.md (exported OpenAPI), operations.md

### 4.5 Key flows

Posting a transaction (Stock In or Stock Out), inside one DB transaction:
1. Validate payload; reject duplicate items, non-positive quantities, future
   dates, inactive item or warehouse.
2. If the `Idempotency-Key` header was already used by this user, return the
   stored transaction instead of creating a new one.
3. Ensure a `stock_levels` row exists for each (item, warehouse)
   (`INSERT ... ON CONFLICT DO NOTHING`).
4. Lock those rows with `SELECT ... FOR UPDATE`, ordered by item id so two
   concurrent postings cannot deadlock.
5. For Stock Out, check every line against the locked quantity; if any is
   short, roll back and return 409 listing all short lines.
6. Generate the transaction number from a per-type, per-day counter row
   that is also locked.
7. Insert header and lines (each with `balance_after`), update
   `stock_levels`, write the audit record.
8. Commit. The `CHECK (quantity >= 0)` constraint is the final safety net.

Voiding: same locking; applies the inverse quantities, sets status to
`voided` with user, time, and reason. Voiding a Stock In fails with 409 if
the goods have already been issued.

Login and session:
1. POST credentials. Verify Argon2id hash, lock state, active flag.
2. Respond with a short-lived access token (JSON body, kept in memory by
   the frontend) and set a refresh token as an HttpOnly, SameSite=Strict
   cookie scoped to `/api/v1/auth`.
3. On 401 the frontend calls `/auth/refresh` once (single flight) and
   retries. Refresh tokens are rotated on every use; reuse of an already
   rotated token revokes the whole token family.

---

## 5. Database schema (PostgreSQL 16)

Conventions
- Primary keys: `bigint GENERATED ALWAYS AS IDENTITY`.
- All tables have `created_at timestamptz NOT NULL DEFAULT now()`;
  mutable tables also have `updated_at`.
- Text uniqueness is case-insensitive through the `citext` extension.
- Quantities: `numeric(14,3)`.
- Foreign keys are `ON DELETE RESTRICT` unless stated.
- Master data is deactivated (`is_active = false`), not deleted, once
  referenced.

### 5.1 Relationship overview

    roles 1---* users 1---* refresh_tokens
      |  *
      |   \
      *    * permissions          (through role_permissions)

    categories 1---* items 1---* stock_levels *---1 warehouses
                       |
                       1
                       |
                       *
    stock_transactions 1---* stock_transaction_lines
            |  *---1 warehouses
            |  *---1 users (created_by, voided_by)

    users 1---* audit_logs

### 5.2 DDL (reference design; the Alembic migrations are the source of truth)

```sql
CREATE EXTENSION IF NOT EXISTS citext;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ---------- access control ----------
CREATE TABLE roles (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        citext       NOT NULL UNIQUE,
    description text,
    is_system   boolean      NOT NULL DEFAULT false,   -- built-in, cannot be deleted
    created_at  timestamptz  NOT NULL DEFAULT now(),
    updated_at  timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE permissions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        varchar(64)  NOT NULL UNIQUE,          -- e.g. 'item:manage'
    description text         NOT NULL
);

CREATE TABLE role_permissions (
    role_id       bigint NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id bigint NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE users (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username              citext       NOT NULL UNIQUE,
    email                 citext       UNIQUE,
    full_name             varchar(150) NOT NULL,
    password_hash         text         NOT NULL,
    role_id               bigint       NOT NULL REFERENCES roles(id),
    is_active             boolean      NOT NULL DEFAULT true,
    must_change_password  boolean      NOT NULL DEFAULT false,
    failed_login_attempts integer      NOT NULL DEFAULT 0,
    locked_until          timestamptz,
    last_login_at         timestamptz,
    password_changed_at   timestamptz  NOT NULL DEFAULT now(),
    created_at            timestamptz  NOT NULL DEFAULT now(),
    updated_at            timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX ix_users_role_id ON users(role_id);

CREATE TABLE refresh_tokens (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    family_id   uuid        NOT NULL,                  -- rotation chain
    token_hash  char(64)    NOT NULL UNIQUE,           -- SHA-256 of the token
    expires_at  timestamptz NOT NULL,
    revoked_at  timestamptz,
    replaced_by bigint      REFERENCES refresh_tokens(id),
    ip_address  inet,
    user_agent  varchar(255),
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_refresh_tokens_user   ON refresh_tokens(user_id);
CREATE INDEX ix_refresh_tokens_family ON refresh_tokens(family_id);

-- ---------- master data ----------
CREATE TABLE categories (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        citext       NOT NULL UNIQUE,
    name        citext       NOT NULL UNIQUE,
    description text,
    is_active   boolean      NOT NULL DEFAULT true,
    created_at  timestamptz  NOT NULL DEFAULT now(),
    updated_at  timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE warehouses (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code        citext       NOT NULL UNIQUE,
    name        citext       NOT NULL UNIQUE,
    address     text,
    is_active   boolean      NOT NULL DEFAULT true,
    created_at  timestamptz  NOT NULL DEFAULT now(),
    updated_at  timestamptz  NOT NULL DEFAULT now()
);

CREATE TABLE items (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku         citext        NOT NULL UNIQUE,
    barcode     varchar(64)   UNIQUE,
    name        varchar(200)  NOT NULL,
    description text,
    category_id bigint        NOT NULL REFERENCES categories(id),
    unit        varchar(20)   NOT NULL,                -- pcs, box, kg ...
    min_stock   numeric(14,3) NOT NULL DEFAULT 0 CHECK (min_stock >= 0),
    is_active   boolean       NOT NULL DEFAULT true,
    created_by  bigint        REFERENCES users(id),
    created_at  timestamptz   NOT NULL DEFAULT now(),
    updated_at  timestamptz   NOT NULL DEFAULT now()
);
CREATE INDEX ix_items_category  ON items(category_id);
CREATE INDEX ix_items_name_trgm ON items USING gin (name gin_trgm_ops);

-- ---------- stock ----------
-- Current balance. Written only by StockService, always under row lock.
CREATE TABLE stock_levels (
    item_id      bigint        NOT NULL REFERENCES items(id),
    warehouse_id bigint        NOT NULL REFERENCES warehouses(id),
    quantity     numeric(14,3) NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    updated_at   timestamptz   NOT NULL DEFAULT now(),
    PRIMARY KEY (item_id, warehouse_id)
);
CREATE INDEX ix_stock_levels_warehouse ON stock_levels(warehouse_id);

CREATE TYPE transaction_type   AS ENUM ('IN', 'OUT');
CREATE TYPE transaction_status AS ENUM ('posted', 'voided');

CREATE TABLE stock_transactions (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transaction_no   varchar(32)        NOT NULL UNIQUE,
    type             transaction_type   NOT NULL,
    status           transaction_status NOT NULL DEFAULT 'posted',
    warehouse_id     bigint             NOT NULL REFERENCES warehouses(id),
    transaction_date date               NOT NULL,
    reference_no     varchar(64),                      -- delivery note, request no.
    counterparty     varchar(150),                     -- supplier or recipient
    notes            text,
    idempotency_key  uuid,
    created_by       bigint             NOT NULL REFERENCES users(id),
    created_at       timestamptz        NOT NULL DEFAULT now(),
    voided_by        bigint             REFERENCES users(id),
    voided_at        timestamptz,
    void_reason      text,
    CONSTRAINT uq_trx_idempotency UNIQUE (created_by, idempotency_key),
    CONSTRAINT ck_trx_void CHECK (
        (status = 'posted' AND voided_by IS NULL AND voided_at IS NULL)
     OR (status = 'voided' AND voided_by IS NOT NULL AND voided_at IS NOT NULL
         AND void_reason IS NOT NULL)
    )
);
CREATE INDEX ix_trx_date       ON stock_transactions(transaction_date DESC, id DESC);
CREATE INDEX ix_trx_warehouse  ON stock_transactions(warehouse_id, transaction_date DESC);
CREATE INDEX ix_trx_type_date  ON stock_transactions(type, transaction_date DESC);
CREATE INDEX ix_trx_created_by ON stock_transactions(created_by);

CREATE TABLE stock_transaction_lines (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transaction_id bigint        NOT NULL REFERENCES stock_transactions(id) ON DELETE CASCADE,
    line_no        smallint      NOT NULL,
    item_id        bigint        NOT NULL REFERENCES items(id),
    quantity       numeric(14,3) NOT NULL CHECK (quantity > 0),
    balance_after  numeric(14,3) NOT NULL CHECK (balance_after >= 0),
    notes          varchar(255),
    UNIQUE (transaction_id, line_no),
    UNIQUE (transaction_id, item_id)
);
CREATE INDEX ix_trx_lines_item ON stock_transaction_lines(item_id, transaction_id);

-- Gap-tolerant, lock-protected counter for readable numbers.
CREATE TABLE transaction_counters (
    type         transaction_type NOT NULL,
    counter_date date             NOT NULL,
    last_value   integer          NOT NULL DEFAULT 0,
    PRIMARY KEY (type, counter_date)
);

-- ---------- audit ----------
CREATE TABLE audit_logs (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint      REFERENCES users(id),      -- NULL for failed login of unknown user
    action      varchar(50) NOT NULL,                  -- 'item.update', 'auth.login_failed'
    entity_type varchar(50),
    entity_id   bigint,
    changes     jsonb,                                 -- {"field": [old, new]}; never secrets
    ip_address  inet,
    request_id  uuid,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_created ON audit_logs(created_at DESC);
CREATE INDEX ix_audit_entity  ON audit_logs(entity_type, entity_id);
CREATE INDEX ix_audit_user    ON audit_logs(user_id, created_at DESC);
```

### 5.3 Design notes
- `stock_levels` is a maintained balance, not a view, so reads are cheap
  and the row gives a natural lock target. The reconciliation query
  (sum of posted IN minus posted OUT per item and warehouse) must always
  equal it; an integration test and an admin health check assert this.
- Lines of a voided transaction are kept. The stock card shows the void as
  a separate reversing row dated at `voided_at`.
- `transaction_no` uses a counter table rather than a sequence so numbers
  restart daily and do not skip on rollback.
- The application DB role owns no superuser rights. `audit_logs`,
  `stock_transactions`, and `stock_transaction_lines` get no DELETE grant
  for the application role, and UPDATE on transactions is limited to the
  void columns.
- Low stock is a query, with no stored state:

      SELECT i.id, i.sku, i.name, i.min_stock,
             COALESCE(SUM(s.quantity), 0) AS total_qty
      FROM items i
      LEFT JOIN stock_levels s ON s.item_id = i.id
      WHERE i.is_active AND i.min_stock > 0
      GROUP BY i.id
      HAVING COALESCE(SUM(s.quantity), 0) <= i.min_stock;

---

## 6. REST API

### 6.1 Conventions
- Base path `/api/v1`. JSON, UTF-8, snake_case fields.
- Auth: `Authorization: Bearer <access token>` on everything except
  login, refresh, and health.
- Quantities are sent as strings (`"12.500"`) to avoid float rounding.
- Dates `YYYY-MM-DD`; timestamps ISO 8601 UTC.
- Lists: `?page=1&page_size=25` (max 100), `?sort=-created_at`,
  `?search=`, plus resource filters. Response:

      { "items": [...], "page": 1, "page_size": 25, "total": 240 }

- Errors use one shape:

      { "error": { "code": "INSUFFICIENT_STOCK",
                   "message": "Stock is not sufficient for 1 item.",
                   "details": [ { "item_id": 12, "sku": "A-001",
                                  "requested": "10.000", "available": "4.000" } ],
                   "request_id": "..." } }

- Status codes: 200, 201, 204, 400 (malformed), 401 (not authenticated),
  403 (no permission), 404, 409 (conflict: duplicate, in use, insufficient
  stock), 422 (validation), 429 (rate limited).
- OpenAPI at `/api/v1/openapi.json`; Swagger UI at `/api/v1/docs`, enabled
  only when `ENABLE_DOCS=true`.

### 6.2 Endpoints

Health
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /health | public | Liveness |
| GET | /health/ready | public | Readiness (DB reachable, migrations at head) |

Auth
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| POST | /auth/login | public | Username + password; returns access token, sets refresh cookie |
| POST | /auth/refresh | refresh cookie | Rotates refresh token, returns new access token |
| POST | /auth/logout | authenticated | Revokes the current refresh token family |
| GET | /auth/me | authenticated | Profile, role, permission list |
| POST | /auth/change-password | authenticated | Current + new password; revokes other sessions |

Users
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /users | user:manage | List, search, filter by role and active |
| POST | /users | user:manage | Create |
| GET | /users/{id} | user:manage | Detail |
| PATCH | /users/{id} | user:manage | Edit name, email, role, active |
| POST | /users/{id}/reset-password | user:manage | Set a temporary password, force change |

Roles
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /permissions | role:manage | Fixed permission catalogue |
| GET | /roles | user:manage or role:manage | List with permissions |
| POST | /roles | role:manage | Create custom role |
| GET | /roles/{id} | role:manage | Detail |
| PATCH | /roles/{id} | role:manage | Rename, set permissions |
| DELETE | /roles/{id} | role:manage | Only if not system and unused |

Categories
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /categories | category:view | List (`?active=`, `?search=`) |
| POST | /categories | category:manage | Create |
| GET | /categories/{id} | category:view | Detail |
| PATCH | /categories/{id} | category:manage | Edit, activate, deactivate |
| DELETE | /categories/{id} | category:manage | Only if unused |

Warehouses
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /warehouses | warehouse:view | List |
| POST | /warehouses | warehouse:manage | Create |
| GET | /warehouses/{id} | warehouse:view | Detail |
| PATCH | /warehouses/{id} | warehouse:manage | Edit, activate, deactivate |
| DELETE | /warehouses/{id} | warehouse:manage | Only if unused |

Items
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /items | item:view | List; filters `category_id`, `active`, `low_stock`, `search`; includes total stock |
| POST | /items | item:manage | Create |
| GET | /items/{id} | item:view | Detail with stock per warehouse |
| PATCH | /items/{id} | item:manage | Edit, activate, deactivate |
| DELETE | /items/{id} | item:manage | Only if no transactions |
| GET | /items/{id}/stock-card | transaction:view | Movements with running balance; `warehouse_id`, `date_from`, `date_to` |

Stock
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /stock | stock:view | Balance per item and warehouse; filters `warehouse_id`, `category_id`, `search` |
| GET | /stock/availability | stock:view | `?item_id=&warehouse_id=` quantity for the entry forms |
| GET | /stock/low | stock:view | Low and out-of-stock items with shortage |
| GET | /stock/low/count | stock:view | Count for the navigation badge |

Transactions
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /transactions | transaction:view | History; filters `type`, `warehouse_id`, `status`, `date_from`, `date_to`, `created_by`, `item_id`, `search` |
| GET | /transactions/{id} | transaction:view | Header and lines |
| POST | /transactions/stock-in | stock_in:create | Post Stock In; accepts `Idempotency-Key` |
| POST | /transactions/stock-out | stock_out:create | Post Stock Out; accepts `Idempotency-Key` |
| POST | /transactions/{id}/void | transaction:void | Body `{ "reason": "..." }` |

Example request, POST /transactions/stock-out:

    {
      "warehouse_id": 1,
      "transaction_date": "2026-12-14",
      "reference_no": "REQ-0098",
      "counterparty": "Production Dept",
      "notes": null,
      "lines": [
        { "item_id": 12, "quantity": "10", "notes": null },
        { "item_id": 31, "quantity": "2.5" }
      ]
    }

Dashboard
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /dashboard/summary | dashboard:view | Card figures |
| GET | /dashboard/movements | dashboard:view | Daily in/out totals, `?days=30` |
| GET | /dashboard/recent-transactions | dashboard:view | Latest 10 |
| GET | /dashboard/stock-distribution | dashboard:view | By warehouse and by category |

Exports (response is an .xlsx attachment)
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /exports/items | report:export + item:view | Same filters as /items |
| GET | /exports/stock | report:export + stock:view | Same filters as /stock |
| GET | /exports/transactions | report:export + transaction:view | Same filters as /transactions; date range required |
| GET | /exports/low-stock | report:export + stock:view | |
| GET | /exports/stock-card/{item_id} | report:export + transaction:view | |

Audit
| Method | Path | Permission | Purpose |
|--------|------|------------|---------|
| GET | /audit-logs | audit:view | Filters `user_id`, `action`, `entity_type`, `date_from`, `date_to` |

---

## 7. Frontend modules

Single-page app. Layout: collapsible sidebar, top bar with low-stock badge
and user menu, content area. Menu entries and action buttons are hidden
when the user lacks the permission; the backend remains the authority.

| Module | Route | Content |
|--------|-------|---------|
| Auth | /login, /change-password | Login form; forced password change screen |
| Dashboard | / | Summary cards, 30-day movement chart, recent transactions, top low-stock, distribution charts |
| Items | /items, /items/new, /items/:id, /items/:id/edit | Table with search, filters, export; form; detail with stock per warehouse and stock card tab |
| Categories | /categories | Table with create/edit modal |
| Warehouses | /warehouses, /warehouses/:id | Table with create/edit modal; detail with stock in that warehouse |
| Stock In | /stock-in/new | Header fields plus editable line grid with item search |
| Stock Out | /stock-out/new | Same, showing available quantity per line and blocking over-issue |
| Stock | /stock | Current balance grid by item and warehouse, export |
| Transactions | /transactions, /transactions/:id | History with filters and export; detail with void action |
| Low Stock | /alerts/low-stock | Low and out-of-stock list, export |
| Users | /users | Table, create/edit drawer, reset password, activate/deactivate |
| Roles | /roles | Role list and permission matrix editor |
| Audit Log | /audit | Filterable log (admin) |
| Profile | /profile | Own details, change password |

Cross-cutting pieces
- `api/client`: Axios instance, bearer header, single-flight refresh on
  401, uniform error mapping to notifications and form field errors.
- API types generated from the backend OpenAPI document, so frontend and
  backend contracts cannot silently diverge.
- `AuthProvider`: current user, permissions, `can(permission)` helper,
  `<RequirePermission>` route guard.
- Shared components: `DataTable` (server pagination, sort, filters kept in
  the URL), `ItemSelect` (debounced remote search), `QuantityInput`,
  `ConfirmDialog`, `ExportButton`, `PageHeader`, error boundary, 403 and
  404 pages.
- Stock In / Stock Out forms generate an idempotency key when opened and
  disable the submit button while a request is in flight.
- UI text is kept in one locale file so the language can be switched later.

---

## 8. Security design

Authentication and sessions
- Argon2id password hashes; minimum length 10, checked against a small
  list of common passwords; no composition rules.
- Access token: JWT HS256, 15 minutes, kept in memory only (never in
  localStorage). Carries user id and a session id; permissions are read
  from the database per request so role changes take effect immediately.
- Refresh token: 256-bit random value, 7 days, HttpOnly + SameSite=Strict
  cookie with path `/api/v1/auth`; `Secure` is set whenever the site is
  served over HTTPS. Only its SHA-256 hash is stored. Rotated on every
  use, with reuse detection that revokes the family.
- Lockout: 5 failed attempts lock the account for 15 minutes. Login errors
  do not reveal whether the username exists, and a dummy hash is verified
  for unknown users to keep timing uniform.
- nginx rate limit on `/api/v1/auth/*` (10 requests per minute per IP).

Authorisation
- Every route declares its permission through a dependency; a test walks
  the route table and fails if any non-public route has none.
- Deny by default.

Input and output
- All input validated by Pydantic with explicit length and range limits;
  unknown fields rejected.
- Queries only through SQLAlchemy bound parameters; sort fields are
  checked against an allow-list.
- Excel export: cell values beginning with `=`, `+`, `-`, or `@` are
  prefixed with an apostrophe to prevent formula injection.
- React escapes output by default; `dangerouslySetInnerHTML` is not used.
- Request body size limited in nginx (1 MB; larger only on the import
  endpoint if it is built).

CSRF
- State-changing endpoints require the bearer header, which a cross-site
  form cannot set. The cookie-only endpoints (`/auth/refresh`,
  `/auth/logout`) are protected by SameSite=Strict plus an Origin check.

Transport and headers
- Published only on 127.0.0.1 by default.
- nginx sets `Content-Security-Policy` (self only), `X-Content-Type-Options:
  nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`,
  `Permissions-Policy`, and hides the server version.
- If the system is opened to the LAN, TLS must be enabled first (see
  section 10).

Secrets and configuration
- `.env` is git-ignored; `.env.example` lists every variable with no real
  values. The backend refuses to start if `JWT_SECRET` is missing, shorter
  than 32 bytes, or equal to the example value.
- The initial admin password comes from the environment and is flagged
  `must_change_password`.

Containers and database
- Backend and nginx run as non-root with read-only root filesystems,
  `no-new-privileges`, and all capabilities dropped.
- Images pinned to specific versions; Python and npm dependencies pinned
  through lock files; `pip-audit` and `npm audit` run as part of checks.
- PostgreSQL is reachable only on the internal Docker network. Migrations
  run as the owner role; the application connects as a separate role with
  DML rights only.

Logging and audit
- Passwords, tokens, and cookies are never logged.
- Security-relevant events go to `audit_logs` (FR-AUD-01).

---

## 9. Testing strategy

| Level | Tooling | What it covers |
|-------|---------|----------------|
| Unit | pytest | Password and token helpers, permission checks, number generation, validation rules, Excel sanitising |
| Integration | pytest + PostgreSQL container | Every endpoint: success, validation, 401, 403, 404, 409; migrations up and down |
| Concurrency | pytest with threads | Parallel Stock Out on one item never oversells; parallel postings never deadlock; duplicate idempotency key creates one transaction |
| Integrity | pytest | After a randomised sequence of in/out/void, `stock_levels` equals the ledger sum |
| Frontend unit | Vitest + Testing Library | Forms, guards, table behaviour, API client refresh logic |
| End-to-end | Playwright against the Compose stack | Login, create master data, stock in, stock out, insufficient stock, void, low-stock alert, export download, permission denial per role |
| Static | ruff, mypy, eslint, tsc | |

Targets: backend line coverage at least 85%, 100% of the stock service
branches. A release requires all suites green on a clean Compose build.

---

## 10. Open questions

Defaults below will be used unless changed at approval.

| # | Question | Default |
|---|----------|---------|
| Q1 | Minimum stock per item (total across warehouses) or per item per warehouse? | Per item, total |
| Q2 | Access from this machine only, or from other devices on the LAN? LAN means TLS and a hostname. | This machine only, 127.0.0.1:8080 |
| Q3 | UI language | Indonesian UI text, English code and docs |
| Q4 | Track unit cost / stock value on Stock In? | No |
| Q5 | Is a dedicated warehouse transfer document needed in v1? | No (v2) |
| Q6 | Is a stock adjustment / opname document needed in v1? | No (v2) |
| Q7 | Are custom roles needed, or are the four fixed roles enough? | Custom roles included, priority "should" |
| Q8 | Bulk item import from Excel in v1? | No (v2 candidate) |
| Q9 | Host port | 8080 |
