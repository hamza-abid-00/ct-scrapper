"""Route registration."""

from fastapi import APIRouter

from app.api.routes import alerts, cron, filters, products, scraper, stores

api_router = APIRouter(prefix="/api")
api_router.include_router(products.router)
api_router.include_router(stores.router)
api_router.include_router(filters.router)
api_router.include_router(scraper.router)
api_router.include_router(cron.router)
api_router.include_router(alerts.router)
