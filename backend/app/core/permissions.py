"""Fixed permission catalogue and default role matrix (REQUIREMENTS §2.2).

The codes are the authority for `require_permission` and the seed. Adding a
permission here makes it available; roles choose from it.
"""

from __future__ import annotations

PERMISSIONS: dict[str, str] = {
    "dashboard:view": "View the dashboard",
    "item:view": "View items",
    "item:manage": "Create and edit items",
    "category:view": "View categories",
    "category:manage": "Create and edit categories",
    "warehouse:view": "View warehouses",
    "warehouse:manage": "Create and edit warehouses",
    "stock:view": "View current stock",
    "stock_in:create": "Post stock-in transactions",
    "stock_out:create": "Post stock-out transactions",
    "transaction:view": "View transaction history",
    "transaction:void": "Void posted transactions",
    "report:export": "Export Excel reports",
    "user:manage": "Manage users",
    "role:manage": "Manage roles",
    "audit:view": "View the audit log",
}

# Built-in roles and their permission sets. "Admin" always receives all
# permissions automatically; the entry is kept explicit for readability.
DEFAULT_ROLES: dict[str, list[str]] = {
    "Admin": list(PERMISSIONS.keys()),
    "Manager": [
        "dashboard:view",
        "item:view",
        "item:manage",
        "category:view",
        "category:manage",
        "warehouse:view",
        "warehouse:manage",
        "stock:view",
        "stock_in:create",
        "stock_out:create",
        "transaction:view",
        "transaction:void",
        "report:export",
    ],
    "Staff": [
        "dashboard:view",
        "item:view",
        "category:view",
        "warehouse:view",
        "stock:view",
        "stock_in:create",
        "stock_out:create",
        "transaction:view",
        "report:export",
    ],
    "Viewer": [
        "dashboard:view",
        "item:view",
        "category:view",
        "warehouse:view",
        "stock:view",
        "transaction:view",
        "report:export",
    ],
}

SYSTEM_ROLE_NAMES = frozenset(DEFAULT_ROLES)
