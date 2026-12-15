"""API router aggregation."""

from fastapi import APIRouter

from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.exports import router as exports_router
from app.api.health import router as health_router
from app.api.items import router as items_router
from app.api.master import categories_router, warehouses_router
from app.api.roles import router as roles_router
from app.api.stock import router as stock_router
from app.api.transactions import card_router
from app.api.transactions import router as transactions_router
from app.api.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(roles_router)
api_router.include_router(categories_router)
api_router.include_router(warehouses_router)
api_router.include_router(items_router)
api_router.include_router(transactions_router)
api_router.include_router(card_router)
api_router.include_router(stock_router)
api_router.include_router(dashboard_router)
api_router.include_router(exports_router)
api_router.include_router(audit_router)
