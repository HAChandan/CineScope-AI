"""Shared pytest setup.

- Windows: psycopg's async mode needs the selector event loop, so set the policy before
  pytest-asyncio creates any loop.
- `db_pools`: opens the real database pools for tests marked `db`, and closes them after.
"""

import asyncio
import sys
from collections.abc import AsyncIterator

import pytest

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.config import get_settings
from app.db import sql_tools
from app.db.connection import Pools, close_pools, create_pools


@pytest.fixture
async def db_pools() -> AsyncIterator[Pools]:
    """Open both pools for one test (skips the test if PostgreSQL isn't reachable)."""
    try:
        pools = await create_pools(get_settings())
    except Exception as exc:
        pytest.skip(f"PostgreSQL not available: {exc}")
    sql_tools.clear_caches()
    yield pools
    await close_pools()
