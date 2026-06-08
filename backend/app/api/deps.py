"""FastAPI dependencies."""

from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_api_key  # noqa: F401  (re-export)
from app.db.session import get_async_db


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async for session in get_async_db():
        yield session


DbDep = Depends(get_db)
ApiKeyDep = Depends(require_api_key)
