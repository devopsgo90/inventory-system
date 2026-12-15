"""Quick NFR-02 timing probe against a running backend (T-509).

Run inside the backend container:

    docker compose exec -T backend python /tmp/perf_check.py

Creates (and later removes) a temporary Admin user, logs in, then measures
p50/p95 latency of the heavy list endpoints and one transaction export.
"""

from __future__ import annotations

import statistics
import time
import uuid

import httpx

from app.core.passwords import hash_password
from app.db.session import session_scope
from app.models.user import Role, User

BASE = "http://127.0.0.1:8000/api/v1"
PW = "perf-" + uuid.uuid4().hex[:12] + "-X9"


def main() -> None:
    db = session_scope()
    uname = f"perfcheck{uuid.uuid4().hex[:8]}"
    admin = db.query(Role).filter(Role.name == "Admin").one()
    user = User(
        username=uname,
        full_name="Perf Check",
        password_hash=hash_password(PW),
        role_id=admin.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    uid = user.id
    db.close()

    c = httpx.Client(timeout=60)
    r = c.post(f"{BASE}/auth/login", json={"username": uname, "password": PW})
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    from datetime import date, timedelta

    today = date.today()
    targets = {
        "GET /items": ("get", "/items", {"page_size": 25}),
        "GET /items?search": ("get", "/items", {"search": "VOL", "page_size": 25}),
        "GET /stock": ("get", "/stock", {"page_size": 25}),
        "GET /transactions": ("get", "/transactions", {"page_size": 25}),
        "GET /stock/low": ("get", "/stock/low", {"page_size": 25}),
        "GET /dashboard/summary": ("get", "/dashboard/summary", {}),
        "GET /dashboard/movements": ("get", "/dashboard/movements", {"days": 30}),
        "GET /dashboard/stock-distribution": ("get", "/dashboard/stock-distribution", {}),
        "GET /exports/stock?cat": (
            "get",
            "/exports/stock",
            {"warehouse_id": 1},
        ),
        "GET /exports/transactions(30d)": (
            "get",
            "/exports/transactions",
            {"date_from": str(today - timedelta(days=30)), "date_to": str(today)},
        ),
    }

    print(f"{'endpoint':38} {'n':>3} {'p50ms':>8} {'p95ms':>8} {'max':>8}")
    for name, (method, path, params) in targets.items():
        samples = []
        for _ in range(7):
            t0 = time.perf_counter()
            res = c.request(method, BASE + path, headers=h, params=params)
            ms = (time.perf_counter() - t0) * 1000
            assert res.status_code == 200, f"{name}: {res.status_code} {res.text[:200]}"
            samples.append(ms)
        samples.sort()
        p50 = statistics.median(samples)
        p95 = samples[min(int(0.95 * len(samples)), len(samples) - 1)]
        print(f"{name:38} {len(samples):>3} {p50:>8.1f} {p95:>8.1f} {samples[-1]:>8.1f}")

    # cleanup: deactivate the temp user (deleting it would need UPDATE rights
    # on audit_logs for the ON DELETE SET NULL, which the app role lacks)
    c.post(f"{BASE}/auth/logout", headers=h)
    db = session_scope()
    target = db.get(User, uid)
    target.is_active = False
    db.commit()
    db.close()
    print("perf check done; temp user deactivated")


if __name__ == "__main__":
    main()
