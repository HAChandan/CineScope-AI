"""Conversation memory: LangGraph's Postgres checkpointer plus a small `threads` table.

- `create_checkpointer(app_pool)` builds an `AsyncPostgresSaver` on the shared `app` pool
  (autocommit, `prepare_threshold=0`, dict rows: see `app.db.connection`) and runs
  `setup()`, which creates/migrates the checkpoint tables in `cinescope_app`.
- The `threads` table stores the metadata the UI lists (title, created/updated times).
  The conversation itself lives in the checkpoints, keyed by `thread_id`.

Every run passes `{"configurable": {"thread_id": ...}}` so the graph loads that thread's
state, and saves a checkpoint after every step. That's what makes follow-up questions and
human-in-the-loop interrupts survive a restart.
"""

import logging
import uuid
from datetime import datetime
from typing import TypedDict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

TITLE_MAX_CHARS = 60

_THREADS_DDL = """
CREATE TABLE IF NOT EXISTS threads (
    thread_id  text PRIMARY KEY,
    title      text NOT NULL DEFAULT 'New chat',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""


class ThreadInfo(TypedDict):
    thread_id: str
    title: str
    created_at: datetime
    updated_at: datetime


async def create_checkpointer(app_pool: AsyncConnectionPool) -> AsyncPostgresSaver:
    """Build the checkpointer on the app pool, create its tables and the threads table."""
    checkpointer = AsyncPostgresSaver(app_pool)  # type: ignore[arg-type]
    await checkpointer.setup()
    await ensure_threads_table(app_pool)
    logger.info("Checkpointer ready (Postgres)")
    return checkpointer


async def ensure_threads_table(app_pool: AsyncConnectionPool) -> None:
    async with app_pool.connection() as conn:
        await conn.execute(_THREADS_DDL)


def make_title(message: str) -> str:
    """Thread title: the first user message, cut to 60 characters."""
    title = " ".join(message.split())
    if len(title) > TITLE_MAX_CHARS:
        title = title[: TITLE_MAX_CHARS - 1].rstrip() + "…"
    return title or "New chat"


async def upsert_thread(
    app_pool: AsyncConnectionPool, thread_id: str, first_message: str | None = None
) -> ThreadInfo:
    """Create the thread row if missing (titled from the first message), else bump updated_at.

    An existing thread keeps its title, except the placeholder "New chat", which is replaced
    by the first real message.
    """
    title = make_title(first_message) if first_message else "New chat"
    async with app_pool.connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO threads (thread_id, title) VALUES (%s, %s)
            ON CONFLICT (thread_id) DO UPDATE SET
                updated_at = now(),
                title = CASE WHEN threads.title = 'New chat' AND %s THEN EXCLUDED.title
                             ELSE threads.title END
            RETURNING thread_id, title, created_at, updated_at
            """,
            (thread_id, title, first_message is not None),
        )
        row = await cur.fetchone()
    assert row is not None
    return ThreadInfo(**row)  # type: ignore[typeddict-item]


async def create_thread(app_pool: AsyncConnectionPool, title: str | None = None) -> ThreadInfo:
    """A new, empty thread with a random id."""
    async with app_pool.connection() as conn:
        cur = await conn.execute(
            "INSERT INTO threads (thread_id, title) VALUES (%s, %s) "
            "RETURNING thread_id, title, created_at, updated_at",
            (uuid.uuid4().hex, make_title(title) if title else "New chat"),
        )
        row = await cur.fetchone()
    assert row is not None
    return ThreadInfo(**row)  # type: ignore[typeddict-item]


async def list_threads(app_pool: AsyncConnectionPool) -> list[ThreadInfo]:
    """All threads, most recently used first."""
    async with app_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT thread_id, title, created_at, updated_at FROM threads ORDER BY updated_at DESC"
        )
        return [ThreadInfo(**row) for row in await cur.fetchall()]  # type: ignore[typeddict-item]


async def get_thread(app_pool: AsyncConnectionPool, thread_id: str) -> ThreadInfo | None:
    async with app_pool.connection() as conn:
        cur = await conn.execute(
            "SELECT thread_id, title, created_at, updated_at FROM threads WHERE thread_id = %s",
            (thread_id,),
        )
        row = await cur.fetchone()
    return ThreadInfo(**row) if row else None  # type: ignore[typeddict-item]


async def delete_thread(
    app_pool: AsyncConnectionPool, checkpointer: AsyncPostgresSaver, thread_id: str
) -> bool:
    """Delete the thread's metadata and all its checkpoints. False if nothing existed."""
    had_state = await checkpointer.aget_tuple({"configurable": {"thread_id": thread_id}})
    await checkpointer.adelete_thread(thread_id)
    async with app_pool.connection() as conn:
        cur = await conn.execute("DELETE FROM threads WHERE thread_id = %s", (thread_id,))
        deleted_rows = cur.rowcount
    return bool(deleted_rows or had_state)
