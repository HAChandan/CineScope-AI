"""GET /api/health: is the API up, and can it reach the database?"""

import logging

from fastapi import APIRouter

from app.api.deps import PoolsDep
from app.api.schemas import HealthOut
from app.config import get_settings

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
async def health(pools: PoolsDep) -> HealthOut:
    db_ok = True
    try:
        async with pools.dvd.connection(timeout=5) as conn:
            await conn.execute("SELECT 1")
    except Exception:
        logger.warning("health: database check failed", exc_info=True)
        db_ok = False
    return HealthOut(
        status="ok" if db_ok else "degraded", db=db_ok, llm_provider=get_settings().llm_provider
    )
