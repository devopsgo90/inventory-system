"""Demo and volume data seeder (T-509).

Creates realistic inventory data straight through SQL (fast) while keeping
every invariant the stock engine guarantees: non-negative balances, a
consistent ledger (NFR-03), sequential balance_after per (item, warehouse),
unique daily transaction numbers and transaction_counters at the max used
value — so /health/ready's reconciliation stays clean on seeded data.

    docker compose exec backend python -m app.seed_demo --profile demo
    docker compose exec backend python -m app.seed_demo --profile volume \
        --items 5000 --transactions 10000

Idempotent per profile run: demo uses stable codes/names and skips rows that
already exist; volume runs tag data with a batch id so repeats add a new set.
"""

from __future__ import annotations

import argparse
import logging
import random
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.logging import configure_logging
from app.db.session import session_scope
from app.models.item import Category, Item, Warehouse
from app.models.stock import (
    StockLevel,
    StockTransaction,
    StockTransactionLine,
    TransactionCounter,
)
from app.models.user import User
from app.seed import seed_reference_data

logger = logging.getLogger("app.seed_demo")

UNITS = ["pcs", "box", "kg", "liter", "meter", "rim", "lusin"]
DEMO_TAG = "DEMO"


def _q3(v: float) -> Decimal:
    return Decimal(str(round(v, 3))).quantize(Decimal("0.001"))


def _pick_user(db: Session) -> int:
    uid = db.scalar(select(User.id).order_by(User.id).limit(1))
    if uid is None:
        raise SystemExit("no users found — run `python -m app.seed` first")
    return int(uid)


class Ledger:
    """Python mirror of the DB ledger used to keep seeded rows consistent."""

    def __init__(self, db: Session) -> None:
        # preload existing balances and daily counters so re-runs and mixed
        # datasets keep balance_after / transaction_no correct
        self.balances: dict[tuple[int, int], Decimal] = {
            (int(i), int(w)): Decimal(str(q))
            for i, w, q in db.execute(
                select(StockLevel.item_id, StockLevel.warehouse_id, StockLevel.quantity)
            )
        }
        self.counters: dict[tuple[str, date], int] = {
            (str(t), d): int(v)
            for t, d, v in db.execute(
                select(
                    TransactionCounter.type,
                    TransactionCounter.counter_date,
                    TransactionCounter.last_value,
                )
            )
        }

    def next_no(self, trx_type: str, on_date: date) -> str:
        self.counters[(trx_type, on_date)] = self.counters.get((trx_type, on_date), 0) + 1
        return f"{trx_type}-{on_date:%Y%m%d}-{self.counters[(trx_type, on_date)]:04d}"

    def apply(self, item_id: int, wh_id: int, signed: Decimal) -> Decimal:
        cur = self.balances.get((item_id, wh_id), Decimal("0")) + signed
        assert cur >= 0, "seed generator bug: negative balance"
        self.balances[(item_id, wh_id)] = cur
        return cur

    def get(self, item_id: int, wh_id: int) -> Decimal:
        return self.balances.get((item_id, wh_id), Decimal("0"))


def _ensure_master(
    db: Session, rng: random.Random, tag: str, n_categories: int, n_items: int, n_wh: int
) -> tuple[list[int], list[int], list[int]]:
    cat_ids = []
    for i in range(n_categories):
        code = f"{tag}-CAT{i + 1:02d}"
        cid = db.scalar(select(Category.id).where(Category.code == code))
        if cid is None:
            res = db.execute(
                insert(Category)
                .values(code=code, name=f"{tag.title()} Category {i + 1}", is_active=True)
                .returning(Category.id)
            )
            cid = int(res.scalar_one())
        cat_ids.append(int(cid))

    wh_ids = []
    for i in range(n_wh):
        code = f"{tag}-WH{i + 1:02d}"
        wid = db.scalar(select(Warehouse.id).where(Warehouse.code == code))
        if wid is None:
            res = db.execute(
                insert(Warehouse)
                .values(
                    code=code,
                    name=f"{tag.title()} Warehouse {i + 1}",
                    address=f"Site {i + 1}",
                    is_active=True,
                )
                .returning(Warehouse.id)
            )
            wid = int(res.scalar_one())
        wh_ids.append(int(wid))

    existing = set(db.scalars(select(Item.sku).where(Item.sku.like(f"{tag}-IT%"))))
    rows = []
    for i in range(n_items):
        sku = f"{tag}-IT{i + 1:05d}"
        if sku in existing:
            continue
        rows.append(
            {
                "sku": sku,
                "barcode": f"{abs(hash(sku)) % 10**13:013d}" if rng.random() < 0.5 else None,
                "name": f"Item {i + 1} {rng.choice(UNITS).title()}",
                "category_id": rng.choice(cat_ids),
                "unit": rng.choice(UNITS),
                "min_stock": _q3(rng.choice([0, 0, 5, 10, 25, 50, 100])),
                "is_active": rng.random() > 0.03,
            }
        )
    if rows:
        db.execute(insert(Item).values(rows))
        logger.info("created %d items", len(rows))
    item_ids = [int(x) for x in db.scalars(select(Item.id).where(Item.sku.like(f"{tag}-IT%")))]
    return cat_ids, wh_ids, item_ids


def _gen_transactions(
    db: Session,
    rng: random.Random,
    ledger: Ledger,
    item_ids: list[int],
    wh_ids: list[int],
    actor: int,
    count: int,
    days_back: int,
    void_rate: float,
    today: date,
) -> None:
    """Build IN/OUT headers + lines in posting order, then bulk insert."""
    if not item_ids:
        return
    trx_rows: list[dict] = []
    line_rows: list[dict] = []

    for _k in range(count):
        on_date = today - timedelta(days=rng.randint(0, days_back - 1))
        wh_id = rng.choice(wh_ids)
        trx_type = "IN" if rng.random() < 0.45 else "OUT"
        n_lines = rng.randint(1, 8)
        pool = list(rng.sample(item_ids, min(n_lines * 3, len(item_ids))))
        chosen: list[int] = []
        for iid in pool:
            if len(chosen) >= n_lines:
                break
            if trx_type == "OUT" and ledger.get(iid, wh_id) <= 0:
                continue
            chosen.append(iid)
        if not chosen:  # nothing issuable: make it an IN to keep history alive
            trx_type = "IN"
            chosen = rng.sample(item_ids, min(n_lines, len(item_ids)))

        no = ledger.next_no(trx_type, on_date)
        created = datetime(on_date.year, on_date.month, on_date.day, 9, 0, tzinfo=UTC) + timedelta(
            minutes=rng.randint(0, 600)
        )
        trx_rows.append(
            {
                "transaction_no": no,
                "type": trx_type,
                "status": "posted",
                "warehouse_id": wh_id,
                "transaction_date": on_date,
                "reference_no": f"REF{rng.randint(10000, 99999)}" if rng.random() < 0.7 else None,
                "counterparty": rng.choice(["Gudang Pusat", "Toko Alpha", "Produksi", "Supplier A"])
                if rng.random() < 0.8
                else None,
                "notes": None,
                "created_by": actor,
                "created_at": created,
            }
        )
        line_no = 0
        last_id = len(trx_rows) - 1  # resolved to real id after insert
        for iid in chosen:
            line_no += 1
            have = ledger.get(iid, wh_id)
            if trx_type == "OUT":
                qty = _q3(min(float(have) * rng.uniform(0.1, 0.9), float(have)))
                if qty <= 0:
                    qty = _q3(float(have))
                if qty <= 0:
                    line_no -= 1
                    continue
            else:
                qty = _q3(rng.uniform(1, 200))
            balance = ledger.apply(iid, wh_id, qty if trx_type == "IN" else -qty)
            line_rows.append(
                {
                    "_trx_idx": last_id,
                    "line_no": line_no,
                    "item_id": iid,
                    "quantity": qty,
                    "balance_after": balance,
                    "notes": None,
                }
            )

    # ids are assigned by identity columns; insert headers RETURNING in chunks
    # (psycopg caps one statement at 65535 bind parameters) and map rows
    trx_ids: list[int] = []
    if trx_rows:
        for i in range(0, len(trx_rows), 3000):
            res = db.execute(
                insert(StockTransaction)
                .values(trx_rows[i : i + 3000])
                .returning(StockTransaction.id)
            )
            trx_ids.extend(int(r[0]) for r in res)
        for ln in line_rows:
            ln["transaction_id"] = trx_ids[ln.pop("_trx_idx")]
        for i in range(0, len(line_rows), 2000):
            db.execute(insert(StockTransactionLine).values(line_rows[i : i + 2000]))

    # void a slice of the transactions just created (reversal keeps the ledger
    # clean; scoping to new ids avoids touching earlier data twice)
    void_targets: list[tuple[int, str]] = []
    if trx_rows:
        for t, y in db.execute(
            select(StockTransaction.id, StockTransaction.type)
            .where(
                StockTransaction.status == "posted",
                StockTransaction.id.in_(set(trx_ids)),
            )
            .order_by(StockTransaction.id.desc())
            .limit(max(1, int(len(trx_rows) * void_rate)))
        ).all():
            void_targets.append((int(t), str(getattr(y, "value", y))))
    for tid, ttype in void_targets:
        lines = db.execute(
            select(StockTransactionLine.item_id, StockTransactionLine.quantity).where(
                StockTransactionLine.transaction_id == tid
            )
        ).all()
        hdr_wh = db.scalar(select(StockTransaction.warehouse_id).where(StockTransaction.id == tid))
        if hdr_wh is None:  # defensive: header vanished mid-run
            continue
        # same guard as the engine: voiding must not make stock negative
        if ttype == "IN" and any(
            ledger.get(int(iid), int(hdr_wh)) < Decimal(str(ln_qty)) for iid, ln_qty in lines
        ):
            continue
        for iid, ln_qty in lines:
            delta = Decimal(str(ln_qty)) * (Decimal("-1") if ttype == "IN" else Decimal(1))
            ledger.apply(int(iid), int(hdr_wh), delta)
        db.execute(
            update(StockTransaction)
            .where(StockTransaction.id == tid)
            .values(
                status="voided",
                voided_by=actor,
                voided_at=datetime.now(UTC),
                void_reason="Seed demo: salah input",
            )
        )

    # final balances + counters
    level_rows: list[dict] = [
        {"item_id": iid, "warehouse_id": wid, "quantity": q}
        for (iid, wid), q in ledger.balances.items()
    ]
    for i in range(0, len(level_rows), 2000):
        chunk = level_rows[i : i + 2000]
        stmt = pg_insert(StockLevel).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["item_id", "warehouse_id"],
            set_={"quantity": stmt.excluded.quantity},
        )
        db.execute(stmt)
    for (ttype, d), v in ledger.counters.items():
        db.execute(
            pg_insert(TransactionCounter)
            .values(type=ttype, counter_date=d, last_value=v)
            .on_conflict_do_update(
                index_elements=["type", "counter_date"],
                set_={"last_value": func.greatest(TransactionCounter.last_value, v)},
            )
        )
    logger.info(
        "seeded %d transactions / %d lines (%d voided)",
        len(trx_rows),
        len(line_rows),
        len(void_targets),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed demo/volume inventory data")
    parser.add_argument("--profile", choices=["demo", "volume"], default="demo")
    parser.add_argument("--items", type=int, default=60, help="items to create")
    parser.add_argument("--transactions", type=int, default=90, help="transaction headers")
    parser.add_argument("--days", type=int, default=45, help="history window in days")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed (demo profile)")
    args = parser.parse_args()

    configure_logging("INFO")
    rng = random.Random(args.seed if args.profile == "demo" else uuid.uuid4().int)
    tag = DEMO_TAG if args.profile == "demo" else f"VOL{uuid.uuid4().hex[:5].upper()}"
    n_wh = 3 if args.profile == "demo" else 4
    n_cat = 8 if args.profile == "demo" else 12

    db = session_scope()
    try:
        seed_reference_data(db)
        actor = _pick_user(db)
        today = date.today()
        _ensure_master(db, rng, tag, n_cat, args.items, n_wh)
        item_ids = [int(i) for i in db.scalars(select(Item.id).where(Item.sku.like(f"{tag}-IT%")))]
        wh_ids = [
            int(w) for w in db.scalars(select(Warehouse.id).where(Warehouse.code.like(f"{tag}-%")))
        ]
        _gen_transactions(
            db,
            rng,
            Ledger(db),
            item_ids,
            wh_ids,
            actor,
            args.transactions,
            args.days,
            0.06,
            today,
        )
        db.commit()
        logger.info("seed_demo finished (tag=%s)", tag)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
