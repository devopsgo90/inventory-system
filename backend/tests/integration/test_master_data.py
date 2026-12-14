"""Master-data API tests (T-306): CRUD, uniqueness, delete rules, search,
field-level diffs, RBAC."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.models.stock import (
    StockLevel,
    StockTransaction,
    StockTransactionLine,
    TransactionStatus,
    TransactionType,
)
from tests.integration.conftest import auth_header, fresh_user

pytestmark = pytest.mark.integration


@pytest.fixture()
def admin_user(db, roles) -> str:
    return fresh_user(db, roles["Admin"]).username


@pytest.fixture()
def admin_client(client, admin_user) -> TestClient:
    client.headers.update(auth_header(client, admin_user))
    return client


def _cat(client: TestClient, code: str = "ELEC", **over) -> dict:
    res = client.post("/api/v1/categories", json={"code": code, "name": f"Cat {code}", **over})
    assert res.status_code == 201, res.text
    return res.json()


def _wh(client: TestClient, code: str = "MAIN", **over) -> dict:
    res = client.post("/api/v1/warehouses", json={"code": code, "name": f"WH {code}", **over})
    assert res.status_code == 201, res.text
    return res.json()


def _item(client: TestClient, cat_id: int, sku: str = "SKU-1", **over) -> dict:
    body = {"sku": sku, "name": f"Item {sku}", "category_id": cat_id, "unit": "pcs", **over}
    res = client.post("/api/v1/items", json=body)
    assert res.status_code == 201, res.text
    return res.json()


# --- categories ---


def test_category_crud_and_conflicts(admin_client) -> None:
    created = _cat(admin_client)
    dup_code = admin_client.post("/api/v1/categories", json={"code": "ELEC", "name": "Other"})
    assert dup_code.status_code == 409
    dup_name = admin_client.post(
        "/api/v1/categories", json={"code": "ELEX", "name": created["name"]}
    )
    assert dup_name.status_code == 409
    patched = admin_client.patch(f"/api/v1/categories/{created['id']}", json={"is_active": False})
    assert patched.status_code == 200 and patched.json()["is_active"] is False
    listed = admin_client.get("/api/v1/categories", params={"active": "false"})
    assert [c["id"] for c in listed.json()["items"]] == [created["id"]]
    assert admin_client.delete(f"/api/v1/categories/{created['id']}").status_code == 204
    assert admin_client.get(f"/api/v1/categories/{created['id']}").status_code == 404


def test_category_in_use_cannot_delete(admin_client) -> None:
    cat = _cat(admin_client, code="USED")
    _item(admin_client, cat["id"], sku="SKU-USED")
    res = admin_client.delete(f"/api/v1/categories/{cat['id']}")
    assert res.status_code == 409


def test_item_cannot_choose_inactive_category(admin_client) -> None:
    cat = _cat(admin_client, code="INACT")
    admin_client.patch(f"/api/v1/categories/{cat['id']}", json={"is_active": False})
    res = admin_client.post(
        "/api/v1/items",
        json={"sku": "SKU-INACT", "name": "Nope", "category_id": cat["id"], "unit": "pcs"},
    )
    assert res.status_code == 400


# --- warehouses ---


def test_warehouse_delete_rules(admin_client, db) -> None:
    wh = _wh(admin_client, code="EMPTY")
    assert admin_client.delete(f"/api/v1/warehouses/{wh['id']}").status_code == 204

    wh2 = _wh(admin_client, code="STOCK")
    cat = _cat(admin_client, code="WCAT")
    item = _item(admin_client, cat["id"], sku="SKU-WH")
    db.add(StockLevel(item_id=item["id"], warehouse_id=wh2["id"], quantity=5))
    db.commit()
    res = admin_client.delete(f"/api/v1/warehouses/{wh2['id']}")
    assert res.status_code == 409


# --- items ---


def test_item_unique_sku_barcode(admin_client) -> None:
    cat = _cat(admin_client, code="ICAT")
    _item(admin_client, cat["id"], sku="DUP", barcode="BC-1")
    assert (
        admin_client.post(
            "/api/v1/items",
            json={"sku": "DUP", "name": "x", "category_id": cat["id"], "unit": "pcs"},
        ).status_code
        == 409
    )
    assert (
        admin_client.post(
            "/api/v1/items",
            json={
                "sku": "DUP2",
                "name": "x",
                "category_id": cat["id"],
                "unit": "pcs",
                "barcode": "BC-1",
            },
        ).status_code
        == 409
    )


def test_item_list_search_total_stock_and_low_flag(admin_client, db) -> None:
    cat = _cat(admin_client, code="LCAT")
    wh = _wh(admin_client, code="LWH")
    low = _item(admin_client, cat["id"], sku="LOW-ONE", min_stock="10")
    high = _item(admin_client, cat["id"], sku="HIGH-TWO", min_stock="1")
    db.add(StockLevel(item_id=low["id"], warehouse_id=wh["id"], quantity=2))
    db.add(StockLevel(item_id=high["id"], warehouse_id=wh["id"], quantity=50))
    db.commit()

    listed = admin_client.get("/api/v1/items").json()
    totals = {i["sku"]: i["total_stock"] for i in listed["items"]}
    assert totals["LOW-ONE"] == "2.000" and totals["HIGH-TWO"] == "50.000"

    lows = admin_client.get("/api/v1/items", params={"low_stock": "true"}).json()
    assert [i["sku"] for i in lows["items"]] == ["LOW-ONE"]

    found = admin_client.get("/api/v1/items", params={"search": "low-on"}).json()
    assert [i["sku"] for i in found["items"]] == ["LOW-ONE"]  # trigram ilike

    by_cat = admin_client.get(
        "/api/v1/items", params={"category_id": cat["id"], "sort": "-total_stock"}
    ).json()
    assert [i["sku"] for i in by_cat["items"]] == ["HIGH-TWO", "LOW-ONE"]


def test_item_detail_stock_and_movements(admin_client, db) -> None:
    cat = _cat(admin_client, code="DCAT")
    wh = _wh(admin_client, code="DWH")
    item = _item(admin_client, cat["id"], sku="DET-1")
    trx = StockTransaction(
        transaction_no="IN-DET-1",
        type=TransactionType.IN,
        status=TransactionStatus.posted,
        warehouse_id=wh["id"],
        transaction_date=date(2026, 12, 15),
        created_by=1,
    )
    db.add(trx)
    db.flush()
    db.add(StockLevel(item_id=item["id"], warehouse_id=wh["id"], quantity=7))
    db.add(
        StockTransactionLine(
            transaction_id=trx.id, line_no=1, item_id=item["id"], quantity=7, balance_after=7
        )
    )
    db.commit()

    res = admin_client.get(f"/api/v1/items/{item['id']}").json()
    assert res["total_stock"] == "7.000"
    assert res["stock_by_warehouse"][0]["warehouse_name"] == "WH DWH"
    mv = res["recent_movements"][0]
    assert mv["type"] == "IN" and mv["balance_after"] == "7.000"


def test_sku_locks_after_transactions_and_delete_rules(admin_client, db) -> None:
    cat = _cat(admin_client, code="SCAT")
    wh = _wh(admin_client, code="SWH")
    item = _item(admin_client, cat["id"], sku="LOCK-1")
    trx = StockTransaction(
        transaction_no="IN-LOCK-1",
        type=TransactionType.IN,
        status=TransactionStatus.posted,
        warehouse_id=wh["id"],
        transaction_date=date(2026, 12, 15),
        created_by=1,
    )
    db.add(trx)
    db.flush()
    db.add(
        StockTransactionLine(
            transaction_id=trx.id, line_no=1, item_id=item["id"], quantity=1, balance_after=1
        )
    )
    db.commit()

    bad = admin_client.patch(f"/api/v1/items/{item['id']}", json={"sku": "LOCK-2"})
    assert bad.status_code == 400
    # non-SKU patch still fine
    ok = admin_client.patch(f"/api/v1/items/{item['id']}", json={"name": "Renamed"})
    assert ok.status_code == 200
    # delete blocked (has lines)
    assert admin_client.delete(f"/api/v1/items/{item['id']}").status_code == 409

    clean = _item(admin_client, cat["id"], sku="FREE-1")
    assert admin_client.delete(f"/api/v1/items/{clean['id']}").status_code == 204


def test_audit_records_field_level_diffs(admin_client, engine) -> None:
    from sqlalchemy import text

    cat = _cat(admin_client, code="ACAT")
    admin_client.patch(f"/api/v1/categories/{cat['id']}", json={"name": "Renamed Cat"})
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT changes FROM audit_logs WHERE action='category_update' "
                "AND entity_id = :id ORDER BY id DESC LIMIT 1"
            ),
            {"id": cat["id"]},
        ).scalar()
    assert row and "old" in str(row) and "Renamed Cat" in str(row)


# --- RBAC on master data ---


def test_master_rbac_viewer_and_staff(client, db, roles) -> None:
    viewer = fresh_user(db, roles["Viewer"])
    hv = auth_header(client, viewer.username)
    assert client.get("/api/v1/items", headers=hv).status_code == 200
    assert client.get("/api/v1/categories", headers=hv).status_code == 200
    assert (
        client.post("/api/v1/categories", headers=hv, json={"code": "X", "name": "X"}).status_code
        == 403
    )

    staff = fresh_user(db, roles["Staff"])
    hs = auth_header(client, staff.username)
    # staff may view items but not manage them
    assert client.get("/api/v1/items", headers=hs).status_code == 200
    assert (
        client.post(
            "/api/v1/items",
            headers=hs,
            json={"sku": "S", "name": "s", "category_id": 1, "unit": "pcs"},
        ).status_code
        == 403
    )

    # unauthenticated
    assert client.get("/api/v1/warehouses", headers={}).status_code == 401
