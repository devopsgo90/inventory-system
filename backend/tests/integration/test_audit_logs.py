"""GET /audit-logs tests (T-507, T-508)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.services.stock import _today_local

pytestmark = pytest.mark.integration


@pytest.fixture()
def admin_client(client, db, roles, scope) -> TestClient:
    from tests.integration.conftest import auth_header, fresh_user

    user = fresh_user(db, roles["Admin"])
    scope["users"].append(user.id)
    client.headers.update(auth_header(client, user.username))
    return client


def test_audit_list_requires_audit_view(client, db, roles, scope) -> None:
    from tests.integration.conftest import auth_header, fresh_user

    viewer = fresh_user(db, roles["Viewer"])
    scope["users"].append(viewer.id)
    res = client.get("/api/v1/audit-logs", headers=auth_header(client, viewer.username))
    assert res.status_code == 403


def test_admin_sees_own_login_event_with_context(admin_client) -> None:
    me = admin_client.get("/api/v1/auth/me").json()
    res = admin_client.get(
        "/api/v1/audit-logs", params={"user_id": me["id"], "action": "login_success"}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["total"] >= 1
    row = body["items"][0]
    assert row["action"] == "login_success"
    assert row["username"] == me["username"]
    assert row["created_at"]


def test_filters_by_entity_type_and_are_newest_first(admin_client, scope) -> None:
    cat = admin_client.post(
        "/api/v1/categories",
        json={"code": f"AC{uuid.uuid4().hex[:6]}", "name": f"AuditCat {uuid.uuid4().hex[:6]}"},
    ).json()
    scope["categories"].append(cat["id"])
    admin_client.patch(f"/api/v1/categories/{cat['id']}", json={"name": cat["name"] + " X"})

    res = admin_client.get(
        "/api/v1/audit-logs", params={"entity_type": "category", "action": "category_update"}
    )
    body = res.json()
    assert body["total"] >= 1
    assert all(
        r["entity_type"] == "category" and r["action"] == "category_update" for r in body["items"]
    )
    created = [r["created_at"] for r in body["items"]]
    assert created == sorted(created, reverse=True)
    hit = next(r for r in body["items"] if r["entity_id"] == cat["id"])
    assert isinstance(hit["changes"], dict)


def test_transaction_post_and_void_are_audited(admin_client, scope) -> None:
    cat = admin_client.post(
        "/api/v1/categories",
        json={"code": f"TC{uuid.uuid4().hex[:6]}", "name": f"TrxCat {uuid.uuid4().hex[:6]}"},
    ).json()["id"]
    wh = admin_client.post(
        "/api/v1/warehouses",
        json={"code": f"TW{uuid.uuid4().hex[:6]}", "name": f"TrxWH {uuid.uuid4().hex[:6]}"},
    ).json()["id"]
    item = admin_client.post(
        "/api/v1/items",
        json={
            "sku": f"TS{uuid.uuid4().hex[:8]}",
            "name": "Trx Item",
            "category_id": cat,
            "unit": "pcs",
        },
    ).json()["id"]
    scope["categories"].append(cat)
    scope["warehouses"].append(wh)
    scope["items"].append(item)
    res = admin_client.post(
        "/api/v1/transactions/stock-in",
        json={
            "warehouse_id": wh,
            "transaction_date": str(_today_local()),
            "lines": [{"item_id": item, "quantity": "1"}],
        },
    )
    tid = res.json()["id"]
    admin_client.post(f"/api/v1/transactions/{tid}/void", json={"reason": "test void"})

    posts = admin_client.get(
        "/api/v1/audit-logs",
        params={"entity_type": "stock_transaction", "action": "transaction_void"},
    ).json()
    mine = [r for r in posts["items"] if r["entity_id"] == tid]
    assert mine
    assert any(r["changes"] and r["changes"].get("reason") == "test void" for r in mine)


def test_pagination_and_unknown_action_filter(admin_client) -> None:
    res = admin_client.get("/api/v1/audit-logs", params={"page_size": 5})
    body = res.json()
    assert len(body["items"]) <= 5
    assert body["page_size"] == 5

    empty = admin_client.get("/api/v1/audit-logs", params={"action": "does_not_exist"})
    assert empty.json()["total"] == 0
    assert empty.json()["items"] == []
