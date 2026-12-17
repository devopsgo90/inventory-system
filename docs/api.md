# API Reference — Inventory Management System

Version `0.1.0`. Generated from the live OpenAPI spec
(`app.openapi()`) by `make docs-api` — do not edit by hand.

Base path: `/api/v1` behind nginx on the same origin as the SPA.

## Authentication

- `POST /auth/login` returns a 15-minute JWT access token (send it as
  `Authorization: Bearer <token>`) and sets a rotating HttpOnly refresh
  cookie scoped to `/api/v1/auth`.
- `POST /auth/refresh` rotates the cookie; `POST /auth/logout` revokes it.
- Every other endpoint requires the bearer header and the permission
  codes listed per endpoint (`x-permissions` in the OpenAPI JSON).
  Deny by default; `must_change_password` blocks everything except the
  auth self-service routes.

## Error envelope

```json
{ "error": { "code": "NOT_FOUND", "message": "…",
  "details": [], "request_id": "uuid" } }
```

Status codes: 400 validation/business, 401 unauthenticated, 403 forbidden,
404 not found, 409 conflict (`CONFLICT`, `INSUFFICIENT_STOCK`,
`IDEMPOTENCY_REPLAY` never — replays return the original 200), 429 rate limit.

## Conventions

- Lists accept `page`, `page_size` (≤ 100), `sort` (allow-listed, `-` prefix
  = DESC) and return `{items, page, page_size, total}`.
- Quantities serialise as fixed-point strings (`"12.500").
- Timestamps are RFC 3339 UTC; dates are `YYYY-MM-DD`.
- Stock In/Out accept an `Idempotency-Key` header (UUID).
- Exports return an `.xlsx` attachment
  (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`) capped at `EXPORT_MAX_ROWS` rows.

## Health

### `GET /api/v1/health` — Health

Liveness: process is up.

Response `200` (application/json): `object`

### `GET /api/v1/health/ready` — Ready

Readiness: DB reachable and migrations at head.

Admins with a valid bearer additionally see ``reconciliation_drift``,
the number of (item, warehouse) pairs whose maintained balance no
longer equals the posted-ledger sum (NFR-03 safety net).

Response `200` (application/json): `any`

## Auth

### `POST /api/v1/auth/change-password` — Change Password

FR-AUTH-04/08: change your own password; clears the forced-change gate.

Request body: `ChangePasswordRequest`

| Field | Type | Notes |
|---|---|---|
| `current_password` | `string` | required |
| `new_password` | `string` | required |

Response `200` (application/json): `TokenResponse`

| Field | Type | Notes |
|---|---|---|
| `access_token` | `string` | required |
| `expires_in` | `int` | required |
| `token_type` | `string` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/auth/login` — Login

FR-AUTH-01/05: exchange credentials for tokens; five failures lock the account.

Request body: `LoginRequest`

| Field | Type | Notes |
|---|---|---|
| `username` | `string` | required |
| `password` | `string` | required |

Response `200` (application/json): `LoginResponse`

| Field | Type | Notes |
|---|---|---|
| `access_token` | `string` | required |
| `expires_in` | `int` | required |
| `token_type` | `string` | required |
| `user` | `UserProfile` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/auth/logout` — Logout

FR-AUTH-02: revoke the current session and clear the cookie.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `refresh_token` | cookie | `string` | no | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/auth/me` — Me

Profile and permission codes of the authenticated user.

Response `200` (application/json): `UserProfile`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `username` | `string` | required |
| `email` | `string` | required |
| `full_name` | `string` | required |
| `role` | `RoleBrief` | required |
| `permissions` | `array[string]` | required |
| `must_change_password` | `bool` | required |

### `POST /api/v1/auth/refresh` — Refresh

FR-AUTH-03: rotate the refresh cookie; token reuse revokes the session family.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `refresh_token` | cookie | `string` | no | — |

Response `200` (application/json): `TokenResponse`

| Field | Type | Notes |
|---|---|---|
| `access_token` | `string` | required |
| `expires_in` | `int` | required |
| `token_type` | `string` | required |
Response `422` (application/json): `HTTPValidationError`

## Users

### `GET /api/v1/users` — List Users

Permission: `user:manage`

FR-USER-01: paged user directory.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `role_id` | query | `int` | no | — |
| `active` | query | `bool` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `UserListResponse`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[UserOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/users` — Create User

Permission: `user:manage`

FR-USER-02: create a user; the first login must change the password.

Request body: `UserCreate`

| Field | Type | Notes |
|---|---|---|
| `username` | `string` | required |
| `full_name` | `string` | required |
| `email` | `string` | — |
| `password` | `string` | required |
| `role_id` | `int` | required |

Response `201` (application/json): `UserOut`
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/users/{user_id}` — Get User

Permission: `user:manage`

FR-USER-01: one user's detail.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `user_id` | path | `int` | yes | — |

Response `200` (application/json): `UserOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `username` | `string` | required |
| `email` | `string` | required |
| `full_name` | `string` | required |
| `role` | `RoleBrief` | required |
| `is_active` | `bool` | required |
| `must_change_password` | `bool` | required |
| `last_login_at` | `string(date-time)` | — |
| `created_at` | `string(date-time)` | required |
Response `422` (application/json): `HTTPValidationError`

### `PATCH /api/v1/users/{user_id}` — Patch User

Permission: `user:manage`

FR-USER-03: update profile fields, role, or active flag.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `user_id` | path | `int` | yes | — |

Request body: `UserPatch`

| Field | Type | Notes |
|---|---|---|
| `full_name` | `string` | — |
| `email` | `string` | — |
| `role_id` | `int` | — |
| `is_active` | `bool` | — |

Response `200` (application/json): `UserOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `username` | `string` | required |
| `email` | `string` | required |
| `full_name` | `string` | required |
| `role` | `RoleBrief` | required |
| `is_active` | `bool` | required |
| `must_change_password` | `bool` | required |
| `last_login_at` | `string(date-time)` | — |
| `created_at` | `string(date-time)` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/users/{user_id}/reset-password` — Reset Password

Permission: `user:manage`

FR-USER-04 / FR-AUTH-07: admin-set new password, force change, revoke sessions.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `user_id` | path | `int` | yes | — |

Request body: `ResetPasswordRequest`

| Field | Type | Notes |
|---|---|---|
| `password` | `string` | required |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

## Roles

### `GET /api/v1/permissions` — List Permissions

Permission: `role:manage`

FR-ROLE-01: the fixed permission catalogue.

Response `200` (application/json): `array[PermissionOut]`

### `GET /api/v1/roles` — List Roles

Permission: `role:manage` AND `user:manage`

FR-ROLE-02: every role with its permission set.

Response `200` (application/json): `RoleListResponse`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[RoleOut]` | required |

### `POST /api/v1/roles` — Create Role

Permission: `role:manage`

FR-ROLE-02: create a custom role.

Request body: `RoleCreate`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | required |
| `description` | `string` | — |
| `permission_codes` | `array[string]` | — |

Response `201` (application/json): `RoleOut`
Response `422` (application/json): `HTTPValidationError`

### `DELETE /api/v1/roles/{role_id}` — Delete Role

Permission: `role:manage`

FR-ROLE-04: delete an unused non-system role.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `role_id` | path | `int` | yes | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/roles/{role_id}` — Get Role

Permission: `role:manage`

FR-ROLE-02: role detail.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `role_id` | path | `int` | yes | — |

Response `200` (application/json): `RoleOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_system` | `bool` | required |
| `permissions` | `array[string]` | required |
Response `422` (application/json): `HTTPValidationError`

### `PATCH /api/v1/roles/{role_id}` — Patch Role

Permission: `role:manage`

FR-ROLE-03: rename or re-grant permissions; system roles are protected.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `role_id` | path | `int` | yes | — |

Request body: `RolePatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `description` | `string` | — |
| `permission_codes` | `array[string]` | — |

Response `200` (application/json): `RoleOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_system` | `bool` | required |
| `permissions` | `array[string]` | required |
Response `422` (application/json): `HTTPValidationError`

## Categories

### `GET /api/v1/categories` — List Categories

Permission: `category:view`

FR-CAT-01: paged category list.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `active` | query | `bool` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `CategoryList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[CategoryOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/categories` — Create Category

Permission: `category:manage`

FR-CAT-02: create a category (code and name are unique).

Request body: `CategoryCreate`

| Field | Type | Notes |
|---|---|---|
| `code` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | — |

Response `201` (application/json): `CategoryOut`
Response `422` (application/json): `HTTPValidationError`

### `DELETE /api/v1/categories/{obj_id}` — Delete Category

Permission: `category:manage`

FR-CAT-03: delete only while never referenced; otherwise deactivate.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/categories/{obj_id}` — Category Detail

Permission: `category:view`

FR-CAT-01: category detail.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Response `200` (application/json): `CategoryOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_active` | `bool` | required |
Response `422` (application/json): `HTTPValidationError`

### `PATCH /api/v1/categories/{obj_id}` — Patch Category

Permission: `category:manage`

FR-CAT-03: rename, describe, or re-activate a category.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Request body: `CategoryPatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `description` | `string` | — |
| `is_active` | `bool` | — |

Response `200` (application/json): `CategoryOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_active` | `bool` | required |
Response `422` (application/json): `HTTPValidationError`

## Warehouses

### `GET /api/v1/warehouses` — List Warehouses

Permission: `warehouse:view`

FR-WH-01: paged warehouse list.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `active` | query | `bool` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `WarehouseList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[WarehouseOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/warehouses` — Create Warehouse

Permission: `warehouse:manage`

FR-WH-02: create a warehouse (code and name are unique).

Request body: `WarehouseCreate`

| Field | Type | Notes |
|---|---|---|
| `code` | `string` | required |
| `name` | `string` | required |
| `address` | `string` | — |

Response `201` (application/json): `WarehouseOut`
Response `422` (application/json): `HTTPValidationError`

### `DELETE /api/v1/warehouses/{obj_id}` — Delete Warehouse

Permission: `warehouse:manage`

FR-WH-03: delete only while never referenced; otherwise deactivate.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/warehouses/{obj_id}` — Warehouse Detail

Permission: `warehouse:view`

FR-WH-01: warehouse detail.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Response `200` (application/json): `WarehouseOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `address` | `string` | required |
| `is_active` | `bool` | required |
Response `422` (application/json): `HTTPValidationError`

### `PATCH /api/v1/warehouses/{obj_id}` — Patch Warehouse

Permission: `warehouse:manage`

FR-WH-03: rename, describe, or re-activate a warehouse.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `obj_id` | path | `int` | yes | — |

Request body: `WarehousePatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `address` | `string` | — |
| `is_active` | `bool` | — |

Response `200` (application/json): `WarehouseOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `address` | `string` | required |
| `is_active` | `bool` | required |
Response `422` (application/json): `HTTPValidationError`

## Items

### `GET /api/v1/items` — List Items

Permission: `item:view`

FR-ITEM-02: paged item search with filters and total-stock column.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `category_id` | query | `int` | no | — |
| `active` | query | `bool` | no | — |
| `low_stock` | query | `bool` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `ItemList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[ItemOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/items` — Create Item

Permission: `item:manage`

FR-ITEM-01: create an item; SKU is unique.

Request body: `ItemCreate`

| Field | Type | Notes |
|---|---|---|
| `sku` | `string` | required |
| `barcode` | `string` | — |
| `name` | `string` | required |
| `description` | `string` | — |
| `category_id` | `int` | required |
| `unit` | `string` | required |
| `min_stock` | `number | string` | default `0` |

Response `201` (application/json): `ItemOut`
Response `422` (application/json): `HTTPValidationError`

### `DELETE /api/v1/items/{item_id}` — Delete Item

Permission: `item:manage`

FR-ITEM-06: delete only while never transacted; otherwise deactivate.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/items/{item_id}` — Item Detail

Permission: `item:view`

FR-ITEM-03: item with per-warehouse stock and recent movements.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Response `200` (application/json): `ItemDetail`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `sku` | `string` | required |
| `barcode` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `category` | `CategoryBrief` | required |
| `unit` | `string` | required |
| `min_stock` | `string` | required |
| `is_active` | `bool` | required |
| `total_stock` | `string` | — |
| `has_photo` | `bool` | default `False` |
| `stock_by_warehouse` | `array[WarehouseStock]` | required |
| `recent_movements` | `array[MovementOut]` | required |
Response `422` (application/json): `HTTPValidationError`

### `PATCH /api/v1/items/{item_id}` — Patch Item

Permission: `item:manage`

FR-ITEM-04/05: update an item; the SKU locks after the first transaction.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Request body: `ItemPatch`

| Field | Type | Notes |
|---|---|---|
| `sku` | `string` | — |
| `barcode` | `string` | — |
| `name` | `string` | — |
| `description` | `string` | — |
| `category_id` | `int` | — |
| `unit` | `string` | — |
| `min_stock` | `number | string` | — |
| `is_active` | `bool` | — |

Response `200` (application/json): `ItemOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `sku` | `string` | required |
| `barcode` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `category` | `CategoryBrief` | required |
| `unit` | `string` | required |
| `min_stock` | `string` | required |
| `is_active` | `bool` | required |
| `total_stock` | `string` | — |
| `has_photo` | `bool` | default `False` |
Response `422` (application/json): `HTTPValidationError`

### `DELETE /api/v1/items/{item_id}/photo` — Delete Item Photo

Permission: `item:manage`

Remove the item's photo.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Response `204`: Successful Response
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/items/{item_id}/photo` — Get Item Photo

Permission: `item:view`

Raw image bytes. The frontend fetches this with the API client (the
access token lives in memory, so a plain <img src> cannot authenticate).

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Response `200` (application/json): `any`
Response `422` (application/json): `HTTPValidationError`

### `PUT /api/v1/items/{item_id}/photo` — Put Item Photo

Permission: `item:manage`

Attach or replace the item's photo (base64 JSON body, <= 700 KB).

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |

Request body: `ItemPhotoIn`

| Field | Type | Notes |
|---|---|---|
| `data` | `string` | required |
| `content_type` | `string` | required |

Response `200` (application/json): `ItemPhotoOut`

| Field | Type | Notes |
|---|---|---|
| `content_type` | `string` | required |
| `size` | `int` | required |
| `updated_at` | `string(date-time)` | required |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/items/{item_id}/stock-card` — Stock Card

Permission: `transaction:view`

FR-HIST-03: per-item ledger with running balance and void rows.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |
| `warehouse_id` | query | `int` | no | — |
| `date_from` | query | `string(date)` | no | — |
| `date_to` | query | `string(date)` | no | — |

Response `200` (application/json): `StockCardOut`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `sku` | `string` | required |
| `balance` | `string` | required |
| `movements` | `array[StockCardRow]` | required |
Response `422` (application/json): `HTTPValidationError`

## Transactions

### `GET /api/v1/transactions` — List Transactions

Permission: `transaction:view`

FR-HIST-01: paged transaction history with filters and search.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `type` | query | `string` | no | — |
| `warehouse_id` | query | `int` | no | — |
| `status` | query | `string` | no | — |
| `date_from` | query | `string(date)` | no | — |
| `date_to` | query | `string(date)` | no | — |
| `created_by` | query | `int` | no | — |
| `item_id` | query | `int` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `TransactionList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[TransactionOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/transactions/stock-in` — Stock In

Permission: `stock_in:create`

FR-TRX-01: post a Stock In; optional Idempotency-Key header replays safely.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `Idempotency-Key` | header | `string` | no | — |

Request body: `TransactionPost`

| Field | Type | Notes |
|---|---|---|
| `warehouse_id` | `int` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | — |
| `counterparty` | `string` | — |
| `notes` | `string` | — |
| `lines` | `array[LineIn]` | required |

Response `200` (application/json): `TransactionOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `notes` | `string` | required |
| `idempotency_key` | `string` | — |
| `created_by` | `int` | required |
| `created_at` | `string(date-time)` | required |
| `voided_by` | `int` | — |
| `voided_at` | `string(date-time)` | — |
| `void_reason` | `string` | — |
| `lines` | `array[LineOut]` | — |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/transactions/stock-out` — Stock Out

Permission: `stock_out:create`

FR-TRX-01/04: post a Stock Out; 409 lists every short line.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `Idempotency-Key` | header | `string` | no | — |

Request body: `TransactionPost`

| Field | Type | Notes |
|---|---|---|
| `warehouse_id` | `int` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | — |
| `counterparty` | `string` | — |
| `notes` | `string` | — |
| `lines` | `array[LineIn]` | required |

Response `200` (application/json): `TransactionOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `notes` | `string` | required |
| `idempotency_key` | `string` | — |
| `created_by` | `int` | required |
| `created_at` | `string(date-time)` | required |
| `voided_by` | `int` | — |
| `voided_at` | `string(date-time)` | — |
| `void_reason` | `string` | — |
| `lines` | `array[LineOut]` | — |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/transactions/{trx_id}` — Transaction Detail

Permission: `transaction:view`

FR-HIST-02: one transaction header with its lines.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `trx_id` | path | `int` | yes | — |

Response `200` (application/json): `TransactionOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `notes` | `string` | required |
| `idempotency_key` | `string` | — |
| `created_by` | `int` | required |
| `created_at` | `string(date-time)` | required |
| `voided_by` | `int` | — |
| `voided_at` | `string(date-time)` | — |
| `void_reason` | `string` | — |
| `lines` | `array[LineOut]` | — |
Response `422` (application/json): `HTTPValidationError`

### `POST /api/v1/transactions/{trx_id}/void` — Void Transaction

Permission: `transaction:void`

FR-TRX-08: void a posted transaction; the reversal keeps the record.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `trx_id` | path | `int` | yes | — |

Request body: `VoidRequest`

| Field | Type | Notes |
|---|---|---|
| `reason` | `string` | required |

Response `200` (application/json): `TransactionOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `notes` | `string` | required |
| `idempotency_key` | `string` | — |
| `created_by` | `int` | required |
| `created_at` | `string(date-time)` | required |
| `voided_by` | `int` | — |
| `voided_at` | `string(date-time)` | — |
| `void_reason` | `string` | — |
| `lines` | `array[LineOut]` | — |
Response `422` (application/json): `HTTPValidationError`

## Stock

### `GET /api/v1/stock` — List Stock

Permission: `stock:view`

FR-WH-04: current balances per item x warehouse.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `search` | query | `string` | no | — |
| `warehouse_id` | query | `int` | no | — |
| `category_id` | query | `int` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `StockList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[StockRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/stock/availability` — Availability

Permission: `stock:view`

FR-TRX-10: available quantity of one item in one warehouse.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | query | `int` | yes | — |
| `warehouse_id` | query | `int` | yes | — |

Response `200` (application/json): `AvailabilityOut`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `warehouse_id` | `int` | required |
| `quantity` | `string` | required |
| `unit` | `string` | required |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/stock/low` — Low Stock

Permission: `stock:view`

FR-ALERT-01/02: low-stock list with shortage quantities.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `category_id` | query | `int` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `LowStockList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[LowStockRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/stock/low/count` — Low Stock Count

Permission: `stock:view`

FR-ALERT-03: badge counts for low and out-of-stock items.

Response `200` (application/json): `LowStockCount`

| Field | Type | Notes |
|---|---|---|
| `low` | `int` | required |
| `out_of_stock` | `int` | required |

## Dashboard

### `GET /api/v1/dashboard/movements` — Movements

Permission: `dashboard:view`

FR-DASH-02: stock-in vs stock-out quantities per day, zero-filled.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `days` | query | `int` | no | 30 |

Response `200` (application/json): `MovementsOut`

| Field | Type | Notes |
|---|---|---|
| `days` | `int` | required |
| `date_from` | `string(date)` | required |
| `date_to` | `string(date)` | required |
| `points` | `array[MovementDay]` | required |
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/dashboard/recent-transactions` — Recent Transactions

Permission: `dashboard:view`

FR-DASH-03: the latest 10 transaction headers with line aggregates.

Response `200` (application/json): `RecentTransactionsOut`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[RecentTransaction]` | required |

### `GET /api/v1/dashboard/stock-distribution` — Stock Distribution

Permission: `dashboard:view`

FR-DASH-05: current stock grouped by warehouse and by category.

Response `200` (application/json): `StockDistributionOut`

| Field | Type | Notes |
|---|---|---|
| `by_warehouse` | `array[DistributionRow]` | required |
| `by_category` | `array[DistributionRow]` | required |

### `GET /api/v1/dashboard/summary` — Summary

Permission: `dashboard:view`

FR-DASH-01: active items, warehouses, low/out of stock, today's postings.

Response `200` (application/json): `DashboardSummary`

| Field | Type | Notes |
|---|---|---|
| `active_items` | `int` | required |
| `warehouses` | `int` | required |
| `low_stock_items` | `int` | required |
| `out_of_stock_items` | `int` | required |
| `transactions_today_in` | `int` | required |
| `transactions_today_out` | `int` | required |

## Exports

### `GET /api/v1/exports/items` — Export Items

Permission: `item:view` AND `report:export`

FR-EXP-01: item master, honouring the current /items filters.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `search` | query | `string` | no | — |
| `category_id` | query | `int` | no | — |
| `active` | query | `bool` | no | — |
| `low_stock` | query | `bool` | no | — |

Response `200` (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet): `xlsx attachment`
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/exports/low-stock` — Export Low Stock

Permission: `report:export` AND `stock:view`

FR-EXP-04: low-stock list with shortage quantities.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `category_id` | query | `int` | no | — |

Response `200` (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet): `xlsx attachment`
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/exports/stock` — Export Stock

Permission: `report:export` AND `stock:view`

FR-EXP-02: current stock per item x warehouse, same filters as /stock.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `warehouse_id` | query | `int` | no | — |
| `category_id` | query | `int` | no | — |
| `search` | query | `string` | no | — |

Response `200` (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet): `xlsx attachment`
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/exports/stock-card/{item_id}` — Export Stock Card

Permission: `report:export` AND `transaction:view`

FR-EXP-05: stock card of one item, same rows as the JSON endpoint.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `item_id` | path | `int` | yes | — |
| `warehouse_id` | query | `int` | no | — |
| `date_from` | query | `string(date)` | no | — |
| `date_to` | query | `string(date)` | no | — |

Response `200` (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet): `xlsx attachment`
Response `422` (application/json): `HTTPValidationError`

### `GET /api/v1/exports/transactions` — Export Transactions

Permission: `report:export` AND `transaction:view`

FR-EXP-03: transaction history, one row per line; date range required.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `date_from` | query | `string(date)` | yes | — |
| `date_to` | query | `string(date)` | yes | — |
| `type` | query | `string` | no | — |
| `status` | query | `string` | no | — |
| `warehouse_id` | query | `int` | no | — |
| `search` | query | `string` | no | — |

Response `200` (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet): `xlsx attachment`
Response `422` (application/json): `HTTPValidationError`

## Audit

### `GET /api/v1/audit-logs` — List Audit Logs

Permission: `audit:view`

FR-AUD-02: who did what and when, newest first.

| Param | In | Type | Required | Default |
|---|---|---|---|---|
| `sort` | query | `string` | no | — |
| `user_id` | query | `int` | no | — |
| `action` | query | `string` | no | — |
| `entity_type` | query | `string` | no | — |
| `date_from` | query | `string(date)` | no | — |
| `date_to` | query | `string(date)` | no | — |
| `page` | query | `int` | no | 1 |
| `page_size` | query | `int` | no | 25 |

Response `200` (application/json): `AuditLogList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[AuditLogRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |
Response `422` (application/json): `HTTPValidationError`

## Schemas

### `AuditLogList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[AuditLogRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `AuditLogRow`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `user_id` | `int` | required |
| `username` | `string` | required |
| `action` | `string` | required |
| `entity_type` | `string` | required |
| `entity_id` | `int` | required |
| `changes` | `object` | required |
| `ip_address` | `string` | required |
| `request_id` | `string` | required |
| `created_at` | `string(date-time)` | required |

### `AvailabilityOut`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `warehouse_id` | `int` | required |
| `quantity` | `string` | required |
| `unit` | `string` | required |

### `CategoryBrief`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |

### `CategoryCreate`

| Field | Type | Notes |
|---|---|---|
| `code` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | — |

### `CategoryList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[CategoryOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `CategoryOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_active` | `bool` | required |

### `CategoryPatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `description` | `string` | — |
| `is_active` | `bool` | — |

### `ChangePasswordRequest`

| Field | Type | Notes |
|---|---|---|
| `current_password` | `string` | required |
| `new_password` | `string` | required |

### `DashboardSummary`

| Field | Type | Notes |
|---|---|---|
| `active_items` | `int` | required |
| `warehouses` | `int` | required |
| `low_stock_items` | `int` | required |
| `out_of_stock_items` | `int` | required |
| `transactions_today_in` | `int` | required |
| `transactions_today_out` | `int` | required |

### `DistributionRow`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |
| `total_quantity` | `string` | required |
| `item_count` | `int` | required |

### `HTTPValidationError`

| Field | Type | Notes |
|---|---|---|
| `detail` | `array[ValidationError]` | — |

### `ItemCreate`

| Field | Type | Notes |
|---|---|---|
| `sku` | `string` | required |
| `barcode` | `string` | — |
| `name` | `string` | required |
| `description` | `string` | — |
| `category_id` | `int` | required |
| `unit` | `string` | required |
| `min_stock` | `number | string` | default `0` |

### `ItemDetail`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `sku` | `string` | required |
| `barcode` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `category` | `CategoryBrief` | required |
| `unit` | `string` | required |
| `min_stock` | `string` | required |
| `is_active` | `bool` | required |
| `total_stock` | `string` | — |
| `has_photo` | `bool` | default `False` |
| `stock_by_warehouse` | `array[WarehouseStock]` | required |
| `recent_movements` | `array[MovementOut]` | required |

### `ItemList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[ItemOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `ItemOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `sku` | `string` | required |
| `barcode` | `string` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `category` | `CategoryBrief` | required |
| `unit` | `string` | required |
| `min_stock` | `string` | required |
| `is_active` | `bool` | required |
| `total_stock` | `string` | — |
| `has_photo` | `bool` | default `False` |

### `ItemPatch`

| Field | Type | Notes |
|---|---|---|
| `sku` | `string` | — |
| `barcode` | `string` | — |
| `name` | `string` | — |
| `description` | `string` | — |
| `category_id` | `int` | — |
| `unit` | `string` | — |
| `min_stock` | `number | string` | — |
| `is_active` | `bool` | — |

### `ItemPhotoIn`

| Field | Type | Notes |
|---|---|---|
| `data` | `string` | required |
| `content_type` | `string` | required |

### `ItemPhotoOut`

| Field | Type | Notes |
|---|---|---|
| `content_type` | `string` | required |
| `size` | `int` | required |
| `updated_at` | `string(date-time)` | required |

### `LineIn`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `quantity` | `number | string` | required |
| `notes` | `string` | — |

### `LineOut`

| Field | Type | Notes |
|---|---|---|
| `line_no` | `int` | required |
| `item_id` | `int` | required |
| `sku` | `string` | required |
| `item_name` | `string` | required |
| `unit` | `string` | required |
| `quantity` | `string` | required |
| `balance_after` | `string` | required |
| `notes` | `string` | required |

### `LoginRequest`

| Field | Type | Notes |
|---|---|---|
| `username` | `string` | required |
| `password` | `string` | required |

### `LoginResponse`

| Field | Type | Notes |
|---|---|---|
| `access_token` | `string` | required |
| `expires_in` | `int` | required |
| `token_type` | `string` | required |
| `user` | `UserProfile` | required |

### `LowStockCount`

| Field | Type | Notes |
|---|---|---|
| `low` | `int` | required |
| `out_of_stock` | `int` | required |

### `LowStockList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[LowStockRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `LowStockRow`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `sku` | `string` | required |
| `item_name` | `string` | required |
| `unit` | `string` | required |
| `category_name` | `string` | required |
| `min_stock` | `string` | required |
| `total_stock` | `string` | required |
| `shortage` | `string` | required |

### `MovementDay`

| Field | Type | Notes |
|---|---|---|
| `date` | `string(date)` | required |
| `quantity_in` | `string` | required |
| `quantity_out` | `string` | required |
| `transactions_in` | `int` | required |
| `transactions_out` | `int` | required |

### `MovementOut`

| Field | Type | Notes |
|---|---|---|
| `transaction_id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `quantity` | `string` | required |
| `balance_after` | `string` | required |
| `warehouse_name` | `string` | required |

### `MovementsOut`

| Field | Type | Notes |
|---|---|---|
| `days` | `int` | required |
| `date_from` | `string(date)` | required |
| `date_to` | `string(date)` | required |
| `points` | `array[MovementDay]` | required |

### `PermissionOut`

| Field | Type | Notes |
|---|---|---|
| `code` | `string` | required |
| `description` | `string` | required |

### `RecentTransaction`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `created_at` | `string(date-time)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `created_by` | `int` | required |
| `created_by_name` | `string` | required |
| `line_count` | `int` | required |
| `total_quantity` | `string` | required |

### `RecentTransactionsOut`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[RecentTransaction]` | required |

### `ResetPasswordRequest`

| Field | Type | Notes |
|---|---|---|
| `password` | `string` | required |

### `RoleBrief`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |

### `RoleCreate`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | required |
| `description` | `string` | — |
| `permission_codes` | `array[string]` | — |

### `RoleListResponse`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[RoleOut]` | required |

### `RoleOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `name` | `string` | required |
| `description` | `string` | required |
| `is_system` | `bool` | required |
| `permissions` | `array[string]` | required |

### `RolePatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `description` | `string` | — |
| `permission_codes` | `array[string]` | — |

### `StockCardOut`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `sku` | `string` | required |
| `balance` | `string` | required |
| `movements` | `array[StockCardRow]` | required |

### `StockCardRow`

| Field | Type | Notes |
|---|---|---|
| `transaction_id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `effective_date` | `string(date)` | required |
| `quantity` | `string` | required |
| `balance` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `voided_at` | `string(date-time)` | required |
| `notes` | `string` | required |

### `StockDistributionOut`

| Field | Type | Notes |
|---|---|---|
| `by_warehouse` | `array[DistributionRow]` | required |
| `by_category` | `array[DistributionRow]` | required |

### `StockList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[StockRow]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `StockRow`

| Field | Type | Notes |
|---|---|---|
| `item_id` | `int` | required |
| `sku` | `string` | required |
| `item_name` | `string` | required |
| `unit` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `quantity` | `string` | required |
| `min_stock` | `string` | required |

### `TokenResponse`

| Field | Type | Notes |
|---|---|---|
| `access_token` | `string` | required |
| `expires_in` | `int` | required |
| `token_type` | `string` | required |

### `TransactionList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[TransactionOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `TransactionOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `transaction_no` | `string` | required |
| `type` | `string` | required |
| `status` | `string` | required |
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | required |
| `counterparty` | `string` | required |
| `notes` | `string` | required |
| `idempotency_key` | `string` | — |
| `created_by` | `int` | required |
| `created_at` | `string(date-time)` | required |
| `voided_by` | `int` | — |
| `voided_at` | `string(date-time)` | — |
| `void_reason` | `string` | — |
| `lines` | `array[LineOut]` | — |

### `TransactionPost`

| Field | Type | Notes |
|---|---|---|
| `warehouse_id` | `int` | required |
| `transaction_date` | `string(date)` | required |
| `reference_no` | `string` | — |
| `counterparty` | `string` | — |
| `notes` | `string` | — |
| `lines` | `array[LineIn]` | required |

### `UserCreate`

| Field | Type | Notes |
|---|---|---|
| `username` | `string` | required |
| `full_name` | `string` | required |
| `email` | `string` | — |
| `password` | `string` | required |
| `role_id` | `int` | required |

### `UserListResponse`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[UserOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `UserOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `username` | `string` | required |
| `email` | `string` | required |
| `full_name` | `string` | required |
| `role` | `RoleBrief` | required |
| `is_active` | `bool` | required |
| `must_change_password` | `bool` | required |
| `last_login_at` | `string(date-time)` | — |
| `created_at` | `string(date-time)` | required |

### `UserPatch`

| Field | Type | Notes |
|---|---|---|
| `full_name` | `string` | — |
| `email` | `string` | — |
| `role_id` | `int` | — |
| `is_active` | `bool` | — |

### `UserProfile`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `username` | `string` | required |
| `email` | `string` | required |
| `full_name` | `string` | required |
| `role` | `RoleBrief` | required |
| `permissions` | `array[string]` | required |
| `must_change_password` | `bool` | required |

### `ValidationError`

| Field | Type | Notes |
|---|---|---|
| `loc` | `array[string | int]` | required |
| `msg` | `string` | required |
| `type` | `string` | required |
| `input` | `` | — |
| `ctx` | `object` | — |

### `VoidRequest`

| Field | Type | Notes |
|---|---|---|
| `reason` | `string` | required |

### `WarehouseCreate`

| Field | Type | Notes |
|---|---|---|
| `code` | `string` | required |
| `name` | `string` | required |
| `address` | `string` | — |

### `WarehouseList`

| Field | Type | Notes |
|---|---|---|
| `items` | `array[WarehouseOut]` | required |
| `page` | `int` | required |
| `page_size` | `int` | required |
| `total` | `int` | required |

### `WarehouseOut`

| Field | Type | Notes |
|---|---|---|
| `id` | `int` | required |
| `code` | `string` | required |
| `name` | `string` | required |
| `address` | `string` | required |
| `is_active` | `bool` | required |

### `WarehousePatch`

| Field | Type | Notes |
|---|---|---|
| `name` | `string` | — |
| `address` | `string` | — |
| `is_active` | `bool` | — |

### `WarehouseStock`

| Field | Type | Notes |
|---|---|---|
| `warehouse_id` | `int` | required |
| `warehouse_name` | `string` | required |
| `quantity` | `string` | required |
