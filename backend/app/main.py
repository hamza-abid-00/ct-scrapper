"""FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import api_router
from app.core.config import settings
from app.core.logging import configure_logging, get_logger

configure_logging("DEBUG" if settings.app_debug else "INFO")
log = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("starting_api", env=settings.app_env)
    yield
    log.info("stopping_api")


app = FastAPI(
    title=settings.app_name,
    description="Canadian Tire product scraper and price monitoring API.",
    version="1.0.0",
    lifespan=lifespan,
    debug=settings.app_debug,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name, "env": settings.app_env}


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    return {
        "message": "Canadian Tire Scraper API",
        "docs": "/docs",
        "openapi": "/openapi.json",
    }
