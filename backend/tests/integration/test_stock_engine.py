"""Stock engine tests (T-402..T-413): API flows, void, reads, concurrency."""

from __future__ import annotations

import random
import threading
import uuid
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.schemas.transactions import LineIn, TransactionPost
from app.services.stock import _today_local
from tests.integration.conftest import auth_header, fresh_user

pytestmark = pytest.mark.integration

# See test_dashboard.py: business day follows app_timezone, not UTC.
TODAY = _today_local()


@pytest.fixture()
def admin_user(db, roles) -> str:
    return fresh_user(db, roles["Admin"]).username


@pytest.fixture()
def admin_client(client, admin_user) -> TestClient:
    client.headers.update(auth_header(client, admin_user))
    return client


@pytest.fixture()
def wh_item(admin_client) -> tuple[int, int]:
    cat = admin_client.post(
        "/api/v1/categories",
        json={"code": f"C{uuid.uuid4().hex[:6]}", "name": f"StockCat {uuid.uuid4().hex[:6]}"},
    ).json()
    wh = admin_client.post(
        "/api/v1/warehouses",
        json={"code": f"W{uuid.uuid4().hex[:6]}", "name": f"WH {uuid.uuid4().hex[:6]}"},
    ).json()
    item = admin_client.post(
        "/api/v1/items",
        json={
            "sku": f"S{uuid.uuid4().hex[:8]}",
            "name": "Widget",
            "category_id": cat["id"],
            "unit": "pcs",
        },
    ).json()
    return wh["id"], item["id"]


def _lines(wh_id, item_id, qty="10"):
    return {
        "warehouse_id": wh_id,
        "transaction_date": str(TODAY),
        "lines": [{"item_id": item_id, "quantity": qty}],
    }


def _post_in(admin_client, wh_id, item_id, qty="10", key=None):
    headers = {"Idempotency-Key": key} if key else {}
    return admin_client.post(
        "/api/v1/transactions/stock-in", json=_lines(wh_id, item_id, qty), headers=headers
    )


# --- posting ---


def test_stock_in_creates_numbered_transaction(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    res = _post_in(admin_client, wh_id, item_id)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["transaction_no"].startswith(f"IN-{TODAY:%Y%m%d}-")
    assert body["lines"][0]["balance_after"] == "10.000"
    avail = admin_client.get(
        "/api/v1/stock/availability", params={"item_id": item_id, "warehouse_id": wh_id}
    )
    assert avail.json()["quantity"] == "10.000"


def test_counter_increments_per_day(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    n1 = _post_in(admin_client, wh_id, item_id).json()["transaction_no"]
    n2 = _post_in(admin_client, wh_id, item_id).json()["transaction_no"]
    assert int(n1.split("-")[-1]) + 1 == int(n2.split("-")[-1])


def test_stock_out_reduces_balance(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    _post_in(admin_client, wh_id, item_id, "25")
    out = admin_client.post("/api/v1/transactions/stock-out", json=_lines(wh_id, item_id, "10"))
    assert out.status_code == 201
    assert out.json()["lines"][0]["balance_after"] == "15.000"
    assert out.json()["transaction_no"].startswith(f"OUT-{TODAY:%Y%m%d}-")


def test_oversell_lists_every_short_line(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    other = admin_client.post(
        "/api/v1/items",
        json={
            "sku": f"S{uuid.uuid4().hex[:8]}",
            "name": "Second",
            "category_id": admin_client.get("/api/v1/items").json()["items"][0]["category"]["id"],
            "unit": "pcs",
        },
    ).json()
    _post_in(admin_client, wh_id, other["id"], "1")  # second item has 1 unit
    res = admin_client.post(
        "/api/v1/transactions/stock-out",
        json={
            "warehouse_id": wh_id,
            "transaction_date": str(TODAY),
            "lines": [
                {"item_id": item_id, "quantity": "5"},  # have 0
                {"item_id": other["id"], "quantity": "9"},
            ],  # have 1
        },
    )
    assert res.status_code == 409
    err = res.json()["error"]
    assert err["code"] == "INSUFFICIENT_STOCK"
    assert len(err["details"]) == 2
    assert {d["item_id"] for d in err["details"]} == {item_id, other["id"]}


def test_payload_validations(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    bad_qty = admin_client.post("/api/v1/transactions/stock-in", json=_lines(wh_id, item_id, "0"))
    assert bad_qty.status_code == 422
    dup = admin_client.post(
        "/api/v1/transactions/stock-in",
        json={
            "warehouse_id": wh_id,
            "transaction_date": str(TODAY),
            "lines": [{"item_id": item_id, "quantity": "1"}, {"item_id": item_id, "quantity": "2"}],
        },
    )
    assert dup.status_code == 422  # FR-TRX-05
    future = admin_client.post(
        "/api/v1/transactions/stock-in",
        json={
            "warehouse_id": wh_id,
            "transaction_date": "2099-01-01",
            "lines": [{"item_id": item_id, "quantity": "1"}],
        },
    )
    assert future.status_code == 400  # FR-TRX-06
    missing_wh = admin_client.post("/api/v1/transactions/stock-in", json=_lines(99999, item_id))
    assert missing_wh.status_code == 400


def test_quantity_precision_rejected_cleanly(admin_client, wh_item) -> None:
    # QA-BUG-1: sub-milligram input used to round to 0 and blow up the
    # CHECK(quantity > 0) constraint as an unhandled 500; finer-than-3dp
    # input was silently rounded. Both must be a clean 422 now.
    wh_id, item_id = wh_item
    for q in ("0.0005", "0.0004", "1.0001", "0.55555"):
        res = admin_client.post("/api/v1/transactions/stock-in", json=_lines(wh_id, item_id, q))
        assert res.status_code == 422, (q, res.text)
    ok = admin_client.post("/api/v1/transactions/stock-in", json=_lines(wh_id, item_id, "0.001"))
    assert ok.status_code == 201


def test_inactive_item_and_warehouse_blocked(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    admin_client.patch(f"/api/v1/items/{item_id}", json={"is_active": False})
    res = _post_in(admin_client, wh_id, item_id)
    assert res.status_code == 400
    admin_client.patch(f"/api/v1/items/{item_id}", json={"is_active": True})
    admin_client.patch(f"/api/v1/warehouses/{wh_id}", json={"is_active": False})
    assert _post_in(admin_client, wh_id, item_id).status_code == 400  # FR-WH-02


# --- idempotency (FR-TRX-09) ---


def test_idempotent_replay_returns_same_transaction(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    key = str(uuid.uuid4())
    first = _post_in(admin_client, wh_id, item_id, key=key)
    again = _post_in(admin_client, wh_id, item_id, key=key)
    assert first.status_code == 201
    assert again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    listed = admin_client.get("/api/v1/transactions", params={"warehouse_id": wh_id}).json()
    assert listed["total"] == 1


def test_bad_idempotency_key_rejected(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    res = _post_in(admin_client, wh_id, item_id, key="not-a-uuid")
    assert res.status_code == 400


# --- void (FR-TRX-08) ---


def test_void_reverses_and_projects_on_card(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    trx = _post_in(admin_client, wh_id, item_id, "10").json()
    res = admin_client.post(
        f"/api/v1/transactions/{trx['id']}/void", json={"reason": "wrong entry"}
    )
    assert res.status_code == 200
    assert res.json()["status"] == "voided"
    assert res.json()["void_reason"] == "wrong entry"
    avail = admin_client.get(
        "/api/v1/stock/availability", params={"item_id": item_id, "warehouse_id": wh_id}
    )
    assert avail.json()["quantity"] == "0.000"  # stock row exists, zeroed
    card = admin_client.get(f"/api/v1/items/{item_id}/stock-card").json()
    kinds = [m["type"] for m in card["movements"]]
    assert kinds == ["IN", "IN-VOID"]  # §5.3: void as reversing row
    assert card["balance"] == "0.000"
    # double void rejected
    assert (
        admin_client.post(
            f"/api/v1/transactions/{trx['id']}/void", json={"reason": "again"}
        ).status_code
        == 409
    )


def test_void_blocked_when_stock_already_consumed(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    trx = _post_in(admin_client, wh_id, item_id, "10").json()
    admin_client.post("/api/v1/transactions/stock-out", json=_lines(wh_id, item_id, "10"))
    res = admin_client.post(
        f"/api/v1/transactions/{trx['id']}/void", json={"reason": "undo the in"}
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "INSUFFICIENT_STOCK"


# --- reads ---


def test_transaction_list_filters_and_detail(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    tin = _post_in(admin_client, wh_id, item_id, "8").json()
    admin_client.post("/api/v1/transactions/stock-out", json=_lines(wh_id, item_id, "3"))
    outs = admin_client.get(
        "/api/v1/transactions", params={"type": "OUT", "warehouse_id": wh_id}
    ).json()
    assert outs["total"] == 1
    by_item = admin_client.get("/api/v1/transactions", params={"item_id": item_id}).json()
    assert by_item["total"] == 2
    search = admin_client.get(
        "/api/v1/transactions", params={"search": tin["transaction_no"]}
    ).json()
    assert search["total"] == 1
    detail = admin_client.get(f"/api/v1/transactions/{tin['id']}").json()
    assert detail["lines"][0]["sku"] == tin["lines"][0]["sku"]


def test_stock_card_running_balance(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    _post_in(admin_client, wh_id, item_id, "10")
    admin_client.post("/api/v1/transactions/stock-out", json=_lines(wh_id, item_id, "4"))
    _post_in(admin_client, wh_id, item_id, "2")
    card = admin_client.get(f"/api/v1/items/{item_id}/stock-card").json()
    assert [str(m["balance"]) for m in card["movements"]] == ["10.000", "6.000", "8.000"]
    assert card["balance"] == "8.000"


def test_stock_views_low_and_count(admin_client, wh_item) -> None:
    wh_id, item_id = wh_item
    admin_client.patch(f"/api/v1/items/{item_id}", json={"min_stock": "5"})
    _post_in(admin_client, wh_id, item_id, "2")
    low = admin_client.get("/api/v1/stock/low").json()
    row = next(r for r in low["items"] if r["item_id"] == item_id)
    assert row["total_stock"] == "2.000" and row["shortage"] == "3.000"
    counted = admin_client.get("/api/v1/stock/low/count").json()
    assert counted["low"] >= 1
    stock = admin_client.get("/api/v1/stock", params={"warehouse_id": wh_id}).json()
    assert [s["item_id"] for s in stock["items"]] == [item_id]


def test_post_and_void_are_audited(admin_client, wh_item, engine) -> None:
    wh_id, item_id = wh_item
    trx = _post_in(admin_client, wh_id, item_id).json()
    admin_client.post(f"/api/v1/transactions/{trx['id']}/void", json={"reason": "test audit"})
    from sqlalchemy import text

    with engine.connect() as conn:
        rows = (
            conn.execute(
                text("SELECT action FROM audit_logs WHERE entity_type='stock_transaction'")
            )
            .scalars()
            .all()
        )
    assert set(rows) >= {"transaction_post", "transaction_void"}


def test_rbac_on_stock_endpoints(client, db, roles, wh_item) -> None:
    wh_id, item_id = wh_item
    viewer = fresh_user(db, roles["Viewer"])
    hv = auth_header(client, viewer.username)
    assert client.get("/api/v1/stock", headers=hv).status_code == 200
    assert (
        client.post(
            "/api/v1/transactions/stock-in", headers=hv, json=_lines(wh_id, item_id)
        ).status_code
        == 403
    )
    staff = fresh_user(db, roles["Staff"])
    hs = auth_header(client, staff.username)
    assert client.get("/api/v1/transactions", headers=hs).status_code == 200
    assert (
        client.post("/api/v1/transactions/1/void", headers=hs, json={"reason": "nope"}).status_code
        == 403
    )  # no void perm


# --- T-412: concurrency at the service layer ---


def _engine_session():
    from app.db.session import session_scope

    return session_scope()


def _mk_service_fixture(db):
    """category/warehouse/item via ORM, returns ids + admin actor id."""
    from app.models.item import Category, Item, Warehouse
    from app.models.user import Role

    uid = uuid.uuid4().hex[:6]
    cat = Category(code=f"c{uid}", name=f"cat{uid}")
    wh = Warehouse(code=f"w{uid}", name=f"wh{uid}")
    admin = db.query(Role).filter_by(name="Admin").one()
    db.add_all([cat, wh])
    db.flush()
    items = [Item(sku=f"s{uid}{i}", name=f"i{i}", category_id=cat.id, unit="pcs") for i in range(4)]
    db.add_all(items)
    db.commit()
    return wh.id, [i.id for i in items], admin.id


def test_parallel_stock_out_never_oversells(admin_client, db, seeded) -> None:
    from app.models.item import Item
    from app.models.stock import StockLevel
    from app.models.user import User
    from app.services import stock as eng

    wh_id, item_ids, actor_id = _mk_service_fixture(db)
    item_a, item_b = item_ids[0], item_ids[1]
    for iid, qty in ((item_a, "10"), (item_b, "10")):
        eng.ensure_stock_row(db, iid, wh_id)
        db.query(StockLevel).filter_by(item_id=iid, warehouse_id=wh_id).update(
            {StockLevel.quantity: Decimal(qty)}
        )
    db.commit()

    results: list[str] = []
    lock = threading.Lock()

    def worker(item_id: int, amount: str) -> None:
        sdb = _engine_session()
        try:
            actor = sdb.get(User, actor_id)
            payload = TransactionPost(
                warehouse_id=wh_id,
                transaction_date=TODAY,
                lines=[LineIn(item_id=item_id, quantity=Decimal(amount))],
            )
            eng.post(sdb, None, actor, "OUT", payload, None)
            sdb.commit()
            with lock:
                results.append("ok")
        except Exception:
            sdb.rollback()
            with lock:
                results.append("fail")
        finally:
            sdb.close()

    # 10 units per item, 6-unit outs: exactly one wins per item -> 2 ok
    threads = [
        threading.Thread(target=worker, args=(i, "6")) for i in (item_a, item_b) for _ in range(3)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 2, results

    def final_qty(item_id: int) -> Decimal:
        sdb = _engine_session()
        try:
            return sdb.get(StockLevel, (item_id, wh_id)).quantity
        finally:
            sdb.close()

    assert final_qty(item_a) == Decimal("4.000")
    assert final_qty(item_b) == Decimal("4.000")
    assert db.get(Item, item_a).id == item_a


def test_concurrent_idempotent_key_creates_one_transaction(db, seeded) -> None:
    from app.models.stock import StockTransaction
    from app.models.user import User
    from app.services import stock as eng

    wh_id, item_ids, actor_id = _mk_service_fixture(db)
    key = uuid.uuid4()

    def worker() -> None:
        sdb = _engine_session()
        try:
            actor = sdb.get(User, actor_id)
            payload = TransactionPost(
                warehouse_id=wh_id,
                transaction_date=TODAY,
                lines=[LineIn(item_id=item_ids[0], quantity=Decimal("1"))],
            )
            eng.post(sdb, None, actor, "IN", payload, key)
            sdb.commit()
        except Exception:
            sdb.rollback()
        finally:
            sdb.close()

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    sdb = _engine_session()
    try:
        n = sdb.query(StockTransaction).filter_by(idempotency_key=key).count()
    finally:
        sdb.close()
    assert n == 1


# --- T-413: randomised posting equals ledger sum ---


def test_randomised_sequence_reconciles(db, seeded) -> None:
    from app.models.user import User
    from app.services import stock as eng

    rng = random.Random(42)
    wh_id, item_ids, actor_id = _mk_service_fixture(db)
    sdb = _engine_session()
    actor = sdb.get(User, actor_id)
    try:
        for i, item_id in enumerate(item_ids):
            payload = TransactionPost(
                warehouse_id=wh_id,
                transaction_date=TODAY,
                lines=[LineIn(item_id=item_id, quantity=Decimal(20 + i))],
            )
            eng.post(sdb, None, actor, "IN", payload, None)
            sdb.commit()
        errors = 0
        for _ in range(120):
            item_id = rng.choice(item_ids)
            qty = Decimal(rng.randint(1, 9))
            out = rng.random() < 0.6
            try:
                payload = TransactionPost(
                    warehouse_id=wh_id,
                    transaction_date=TODAY,
                    lines=[LineIn(item_id=item_id, quantity=qty)],
                )
                eng.post(sdb, None, actor, "OUT" if out else "IN", payload, None)
                sdb.commit()
            except Exception:
                sdb.rollback()
                errors += 1
        drift = [d for d in eng.reconciliation_drift(sdb) if d["item_id"] in item_ids]
        assert drift == [], drift
        assert errors < 120  # some outs succeeded too
    finally:
        sdb.close()
