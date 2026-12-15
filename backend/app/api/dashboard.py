"""Dashboard read endpoints (T-501, FR-DASH-01..05).

All figures are computed live from the same queries the rest of the API
uses; nothing is cached or stored (design decision 5).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.deps import DbSession, require_permission
from app.schemas.reporting import (
    DashboardSummary,
    MovementDay,
    MovementsOut,
    RecentTransaction,
    RecentTransactionsOut,
    StockDistributionOut,
)
from app.services import reporting
from app.services.stock import _today_local

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

_view = Depends(require_permission("dashboard:view"))


@router.get("/summary", response_model=DashboardSummary, dependencies=[_view])
def summary(db: DbSession):
    """FR-DASH-01: active items, warehouses, low/out of stock, today's postings."""
    return DashboardSummary.model_validate(reporting.summary_counts(db, _today_local()))


@router.get("/movements", response_model=MovementsOut, dependencies=[_view])
def movements(db: DbSession, days: int = Query(default=30, ge=1, le=90)):
    """FR-DASH-02: stock-in vs stock-out quantities per day, zero-filled."""
    today = _today_local()
    points = reporting.movements_by_day(db, days, today)
    return MovementsOut(
        days=days,
        date_from=points[0]["date"],
        date_to=today,
        points=[MovementDay.model_validate(p) for p in points],
    )


@router.get("/recent-transactions", response_model=RecentTransactionsOut, dependencies=[_view])
def recent_transactions(db: DbSession):
    """FR-DASH-03: the latest 10 transaction headers with line aggregates."""
    rows = reporting.recent_transactions(db, limit=10)
    return RecentTransactionsOut(items=[RecentTransaction.model_validate(r) for r in rows])


@router.get("/stock-distribution", response_model=StockDistributionOut, dependencies=[_view])
def stock_distribution(db: DbSession):
    """FR-DASH-05: current stock grouped by warehouse and by category."""
    return StockDistributionOut.model_validate(reporting.stock_distribution(db))
