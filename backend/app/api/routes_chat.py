"""POST /api/chat and /api/chat/resume: run the graph and stream SSE events.

One run per thread at a time: a second request for a thread that is still running gets
409. `/chat` on a thread waiting for plan approval also gets 409 (answer it with
`/chat/resume`), and `/chat/resume` on a thread that isn't waiting gets 409.
"""

import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from langgraph.types import Command
from sse_starlette import EventSourceResponse

from app.api.deps import GraphDep, PoolsDep
from app.api.schemas import ChatRequest, ResumeRequest
from app.graph.builder import make_input, resume_config, run_config
from app.graph.streaming import Event, stream_run
from app.memory.checkpointer import upsert_thread

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

PING_SECONDS = 15


async def pending_interrupt(graph: Any, thread_id: str) -> bool:
    return bool((await graph.aget_state(run_config(thread_id))).interrupts)


def claim_thread(request: Request, thread_id: str) -> None:
    active: set[str] = request.app.state.active_threads
    if thread_id in active:
        raise HTTPException(409, "This thread is already running a request. Wait for it to finish.")
    active.add(thread_id)


async def released(
    request: Request, thread_id: str, events: AsyncIterator[Event]
) -> AsyncIterator[Event]:
    """Pass the events through and free the thread when the stream ends (or the client leaves)."""
    try:
        async for event in events:
            yield event
    finally:
        request.app.state.active_threads.discard(thread_id)


@router.post("", summary="Ask a question (SSE stream)")
async def chat(
    body: ChatRequest,
    request: Request,
    graph: GraphDep,
    pools: PoolsDep,
) -> EventSourceResponse:
    if await pending_interrupt(graph, body.thread_id):
        raise HTTPException(
            409,
            "This thread is waiting for plan approval. Answer it with POST /api/chat/resume "
            "(approve, edit or reject) before asking a new question.",
        )
    claim_thread(request, body.thread_id)
    try:
        await upsert_thread(pools.app, body.thread_id, body.message)
    except Exception:
        request.app.state.active_threads.discard(body.thread_id)
        raise
    config = run_config(body.thread_id, require_approval=body.require_approval)
    logger.info(
        "chat: thread=%s approval=%s %r", body.thread_id, body.require_approval, body.message
    )
    events = stream_run(graph, make_input(body.message), config)
    return EventSourceResponse(released(request, body.thread_id, events), ping=PING_SECONDS)


@router.post("/resume", summary="Answer a plan approval (SSE stream)")
async def resume(
    body: ResumeRequest,
    request: Request,
    graph: GraphDep,
    pools: PoolsDep,
) -> EventSourceResponse:
    if not await pending_interrupt(graph, body.thread_id):
        raise HTTPException(409, "This thread isn't waiting for a plan approval.")
    claim_thread(request, body.thread_id)
    try:
        await upsert_thread(pools.app, body.thread_id)
    except Exception:
        request.app.state.active_threads.discard(body.thread_id)
        raise
    logger.info("chat.resume: thread=%s decision=%s", body.thread_id, body.decision)
    events = stream_run(graph, Command(resume=body.resume_value()), resume_config(body.thread_id))
    return EventSourceResponse(released(request, body.thread_id, events), ping=PING_SECONDS)
