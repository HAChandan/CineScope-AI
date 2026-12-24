"""Async connection pools for the two databases.

- `dvd`: the dvdrental database, as the read-only `cinescope_ro` user. Used by the SQL tools.
- `app`: the `cinescope_app` database. Used for LangGraph checkpoints and thread metadata (B9).

The pools live in a module-level holder so the FastAPI lifespan (B10), scripts and tests share
the same objects: call `await create_pools(settings)` once, `get_pools()` anywhere, and
`await close_pools()` on shutdown.

Windows: psycopg's async mode doesn't work on the default Proactor event loop. Run async code
with `asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)` (scripts) or start the server
through `run.py` (which sets the selector policy).
"""

import logging
from dataclasses import dataclass

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pools:
    dvd: AsyncConnectionPool
    app: AsyncConnectionPool


_pools: Pools | None = None


async def create_pools(settings: Settings) -> Pools:
    """Open both pools (idempotent: returns the existing pools if already open)."""
    global _pools
    if _pools is not None:
        return _pools

    dvd = AsyncConnectionPool(
        conninfo=settings.dvd_db_url,
        min_size=1,
        max_size=5,
        open=False,
        name="dvd",
        # Belt and braces on top of the role settings from setup_db.sql.
        kwargs={
            "options": (
                f"-c statement_timeout={settings.sql_timeout_ms} "
                "-c default_transaction_read_only=on"
            ),
            "application_name": "cinescope-sql",
        },
    )
    # Settings AsyncPostgresSaver needs when given a pool: autocommit, no prepared
    # statements (prepare_threshold=0) and dict rows.
    app = AsyncConnectionPool(
        conninfo=settings.app_db_url,
        min_size=1,
        max_size=5,
        open=False,
        name="app",
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
            "application_name": "cinescope-app",
        },
    )
    try:
        await dvd.open(wait=True, timeout=10)
        await app.open(wait=True, timeout=10)
    except Exception:
        await dvd.close()
        await app.close()
        logger.exception("Could not open database pools")
        raise

    _pools = Pools(dvd=dvd, app=app)
    logger.info("Database pools opened (dvd, app)")
    return _pools


def get_pools() -> Pools:
    """Return the open pools, or raise if `create_pools()` hasn't been called."""
    if _pools is None:
        raise RuntimeError(
            "Database pools are not open. Call `await create_pools(settings)` first."
        )
    return _pools


async def close_pools() -> None:
    """Close both pools. Safe to call when they're already closed."""
    global _pools
    if _pools is None:
        return
    pools, _pools = _pools, None
    await pools.dvd.close()
    await pools.app.close()
    logger.info("Database pools closed")
