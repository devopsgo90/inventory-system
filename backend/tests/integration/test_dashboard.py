"""Dashboard API tests (T-501, verified by T-508).

Data is asserted as deltas from a pre-captured baseline (shared DB) and
everything created here is purged via the ``scope`` fixture so the older
global-assert suites keep passing in any order.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.services.stock import _today_local

pytestmark = pytest.mark.integration

# "today" must match the app's business day (app_timezone), not the
# container's UTC date — they diverge between 00:00 and 07:00 WIB.
TODAY = _today_local()


@pytest.fixture()
def admin_client(client, db, roles, scope) -> TestClient:
    from tests.integration.conftest import auth_header, fresh_user

    user = fresh_user(db, roles["Admin"])
    scope["users"].append(user.id)
    client.headers.update(auth_header(client, user.username))
    return client


def _mk_cat(admin_client, scope) -> int:
    cid = admin_client.post(
        "/api/v1/categories",
        json={"code": f"DC{uuid.uuid4().hex[:6]}", "name": f"DashCat {uuid.uuid4().hex[:6]}"},
    ).json()["id"]
    scope["categories"].append(cid)
    return cid


def _mk_wh(admin_client, scope) -> int:
    wid = admin_client.post(
        "/api/v1/warehouses",
        json={"code": f"DW{uuid.uuid4().hex[:6]}", "name": f"DashWH {uuid.uuid4().hex[:6]}"},
    ).json()["id"]
    scope["warehouses"].append(wid)
    return wid


def _mk_item(admin_client, scope, cat_id: int, min_stock: str = "0") -> int:
    iid = admin_client.post(
        "/api/v1/items",
        json={
            "sku": f"DS{uuid.uuid4().hex[:8]}",
            "name": f"Dash Item {uuid.uuid4().hex[:6]}",
            "category_id": cat_id,
            "unit": "pcs",
            "min_stock": min_stock,
        },
    ).json()["id"]
    scope["items"].append(iid)
    return iid


def _post_in(admin_client, wh_id: int, item_id: int, qty: str):
    res = admin_client.post(
        "/api/v1/transactions/stock-in",
        json={
            "warehouse_id": wh_id,
            "transaction_date": str(TODAY),
            "lines": [{"item_id": item_id, "quantity": qty}],
        },
    )
    assert res.status_code == 201, res.text
    return res


def test_summary_cards_are_correct_deltas(admin_client, scope) -> None:
    before = admin_client.get("/api/v1/dashboard/summary").json()

    cat = _mk_cat(admin_client, scope)
    wh = _mk_wh(admin_client, scope)
    low_item = _mk_item(admin_client, scope, cat, min_stock="10")  # becomes low
    _mk_item(admin_client, scope, cat)  # stays at zero stock
    _post_in(admin_client, wh, low_item, "5")

    after = admin_client.get("/api/v1/dashboard/summary").json()
    assert after["active_items"] == before["active_items"] + 2
    assert after["warehouses"] == before["warehouses"] + 1
    assert after["low_stock_items"] == before["low_stock_items"] + 1
    assert after["out_of_stock_items"] == before["out_of_stock_items"] + 1
    assert after["transactions_today_in"] == before["transactions_today_in"] + 1
    assert after["transactions_today_out"] == before["transactions_today_out"]


def test_movements_series_is_zero_filled_and_matches_ledger(admin_client, scope, db) -> None:
    from sqlalchemy import func, select

    from app.models.stock import StockTransaction, StockTransactionLine

    cat = _mk_cat(admin_client, scope)
    wh = _mk_wh(admin_client, scope)
    item = _mk_item(admin_client, scope, cat, min_stock="1")
    _post_in(admin_client, wh, item, "7")
    out = admin_client.post(
        "/api/v1/transactions/stock-out",
        json={
            "warehouse_id": wh,
            "transaction_date": str(TODAY),
            "lines": [{"item_id": item, "quantity": "3"}],
        },
    )
    assert out.status_code == 201, out.text

    res = admin_client.get("/api/v1/dashboard/movements", params={"days": 7})
    assert res.status_code == 200
    body = res.json()
    assert body["days"] == 7
    points = body["points"]
    assert len(points) == 7
    assert points[-1]["date"] == str(TODAY)
    assert points[0]["date"] == str(date.fromordinal(TODAY.toordinal() - 6))
    days = [date.fromisoformat(p["date"]) for p in points]
    assert days == sorted(days)
    import itertools

    assert all(b.toordinal() - a.toordinal() == 1 for a, b in itertools.pairwise(days))

    # today's totals must equal the posted ledger for today (FR-DASH-02)
    def ledger(trx_type: str) -> Decimal:
        value = db.scalar(
            select(func.sum(StockTransactionLine.quantity))
            .select_from(StockTransactionLine)
            .join(
                StockTransaction,
                StockTransaction.id == StockTransactionLine.transaction_id,
            )
            .where(
                StockTransaction.status == "posted",
                StockTransaction.type == trx_type,
                StockTransaction.transaction_date == TODAY,
            )
        )
        return Decimal(str(value or 0))

    assert Decimal(points[-1]["quantity_in"]) == ledger("IN")
    assert Decimal(points[-1]["quantity_out"]) == ledger("OUT")


def test_movements_days_parameter_bounds(admin_client) -> None:
    assert admin_client.get("/api/v1/dashboard/movements", params={"days": 0}).status_code == 422
    assert admin_client.get("/api/v1/dashboard/movements", params={"days": 91}).status_code == 422


def test_recent_transactions_newest_first(admin_client, scope) -> None:
    cat = _mk_cat(admin_client, scope)
    wh = _mk_wh(admin_client, scope)
    item = _mk_item(admin_client, scope, cat)
    _post_in(admin_client, wh, item, "1")
    second = _post_in(admin_client, wh, item, "2")

    res = admin_client.get("/api/v1/dashboard/recent-transactions")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) <= 10
    assert items[0]["transaction_no"] == second.json()["transaction_no"]
    created = [i["created_at"] for i in items]
    assert created == sorted(created, reverse=True)
    assert items[0]["line_count"] == 1
    assert Decimal(items[0]["total_quantity"]) == Decimal("2")
    assert items[0]["created_by_name"]


def test_stock_distribution_scoped_to_new_group(admin_client, scope) -> None:
    cat = _mk_cat(admin_client, scope)
    wh = _mk_wh(admin_client, scope)
    a = _mk_item(admin_client, scope, cat)
    b = _mk_item(admin_client, scope, cat)
    _post_in(admin_client, wh, a, "6")
    _post_in(admin_client, wh, b, "4")

    body = admin_client.get("/api/v1/dashboard/stock-distribution").json()
    wh_row = next(r for r in body["by_warehouse"] if r["id"] == wh)
    assert Decimal(wh_row["total_quantity"]) == Decimal("10")
    assert wh_row["item_count"] == 2
    cat_row = next(r for r in body["by_category"] if r["id"] == cat)
    assert Decimal(cat_row["total_quantity"]) == Decimal("10")
    assert cat_row["item_count"] == 2


def test_dashboard_requires_permission(client, db, roles, scope) -> None:
    from app.models.user import Role
    from tests.integration.conftest import auth_header, fresh_user

    # a role without dashboard:view must be rejected
    custom = Role(name=f"NoDash{uuid.uuid4().hex[:6]}", is_system=False, permissions=[])
    db.add(custom)
    db.commit()
    scope["roles"].append(custom.id)
    user = fresh_user(db, custom)
    scope["users"].append(user.id)
    headers = auth_header(client, user.username)
    for path in (
        "/api/v1/dashboard/summary",
        "/api/v1/dashboard/movements",
        "/api/v1/dashboard/recent-transactions",
        "/api/v1/dashboard/stock-distribution",
    ):
        res = client.get(path, headers=headers)
        assert res.status_code == 403, path
