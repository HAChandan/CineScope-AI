"""Thread endpoints: create, list, detail (turn history), delete."""

from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import CheckpointerDep, GraphDep, PoolsDep
from app.api.schemas import DeletedOut, ThreadCreate, ThreadDetail, ThreadOut, Turn
from app.graph.builder import run_config
from app.memory.checkpointer import create_thread, delete_thread, get_thread, list_threads
from app.memory.history import build_turns

router = APIRouter(prefix="/threads", tags=["threads"])


@router.post("", response_model=ThreadOut, status_code=201)
async def create(pools: PoolsDep, body: ThreadCreate | None = None) -> Any:
    return await create_thread(pools.app, body.title if body else None)


@router.get("", response_model=list[ThreadOut])
async def list_all(pools: PoolsDep) -> Any:
    return await list_threads(pools.app)


@router.get("/{thread_id}", response_model=ThreadDetail)
async def detail(thread_id: str, pools: PoolsDep, graph: GraphDep) -> ThreadDetail:
    info = await get_thread(pools.app, thread_id)
    turns, pending = await build_turns(graph, run_config(thread_id))
    if info is None and not turns:
        raise HTTPException(404, f"Thread {thread_id!r} not found")
    return ThreadDetail(
        thread_id=thread_id,
        title=info["title"] if info else (turns[0]["question"][:60] if turns else "New chat"),
        turns=[Turn(**turn) for turn in turns],
        pending_interrupt=pending,
    )


@router.delete("/{thread_id}", response_model=DeletedOut)
async def delete(
    thread_id: str,
    pools: PoolsDep,
    checkpointer: CheckpointerDep,
) -> DeletedOut:
    if not await delete_thread(pools.app, checkpointer, thread_id):
        raise HTTPException(404, f"Thread {thread_id!r} not found")
    return DeletedOut(deleted=True)
