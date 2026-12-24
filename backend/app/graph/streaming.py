"""LangGraph stream -> the SSE events of the API contract (BACKEND_PLAN Section 9).

Two parts:

- `instrument(agent, node)` wraps a graph node so it reports `agent_start` / `agent_end`
  (with `duration_ms`) through LangGraph's `custom` stream (`get_stream_writer()`). Outside a
  custom-mode stream the writer does nothing, so instrumented nodes work everywhere.
- `stream_run(graph, graph_input, config)` runs the graph with
  `stream_mode=["updates", "messages", "custom"]` and yields `{"event", "data"}` dicts, the
  format `sse_starlette.EventSourceResponse` sends. `done` is always the last event.
"""

import inspect
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from langchain_core.messages import AIMessageChunk
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.errors import GraphBubbleUp

from app.agents.state import AgentState, Source, current_turn, merge_sources

logger = logging.getLogger(__name__)

Event = dict[str, str]  # {"event": name, "data": JSON text}
Node = Callable[..., Awaitable[AgentState]]

# Node name -> agent name in events. The planner is the supervisor's planning step.
EVENT_AGENT = {
    "planner": "supervisor",
    "supervisor": "supervisor",
    "sql_agent": "sql_agent",
    "research_agent": "research_agent",
    "analyst": "analyst",
    "writer": "writer",
    "critic": "critic",
}


def describe_task(node: str, state: AgentState) -> str:
    """The `task` shown in `agent_start`."""
    if node == "planner":
        return f"Planning: {state.get('question', '')}"
    if node == "supervisor":
        return "Choosing the next step"
    if node == "writer":
        return "Revising the report" if state.get("review_feedback") else "Writing the report"
    if node == "critic":
        return "Reviewing the report"
    return state.get("next_task") or state.get("question", "")


def update_status(update: AgentState | None) -> str:
    """'error' when a worker finished but reported a failure (it never raises)."""
    for result in (update or {}).get("sql_results", []):
        if result.get("error"):
            return "error"
    return "ok"


def instrument(node_name: str, fn: Node) -> Node:
    """Wrap a node so it emits `agent_start` / `agent_end` custom stream events."""
    agent = EVENT_AGENT.get(node_name, node_name)
    passes_config = "config" in inspect.signature(fn).parameters

    async def node(state: AgentState, config: RunnableConfig) -> AgentState:
        write = get_stream_writer()
        write({"event": "agent_start", "agent": agent, "task": describe_task(node_name, state)})
        start = time.perf_counter()
        status = "error"
        try:
            update = await (fn(state, config) if passes_config else fn(state))
            status = update_status(update)
            return update
        except GraphBubbleUp:  # interrupt / control flow, not an error
            status = "ok"
            raise
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000)
            write(
                {"event": "agent_end", "agent": agent, "status": status, "duration_ms": duration_ms}
            )

    node.__name__ = getattr(fn, "__name__", node_name)
    node.__doc__ = fn.__doc__
    return node


# ---------------------------------------------------------------------------------------
# Stream -> events
# ---------------------------------------------------------------------------------------


def sse(event: str, data: Any) -> Event:
    return {"event": event, "data": json.dumps(data, ensure_ascii=False, default=str)}


def update_events(node: str, update: AgentState) -> list[Event]:
    """Events for one root-graph node update."""
    events: list[Event] = []
    if node in ("planner", "approval_gate") and update.get("plan"):
        events.append(sse("plan", {"steps": update["plan"]}))
    elif node == "sql_agent":
        for result in update.get("sql_results", []):
            events.append(sse("sql", result))
            if result.get("error"):
                events.append(
                    sse("error", {"message": result["error"], "agent": node, "recoverable": True})
                )
    elif node == "research_agent":
        events += [sse("research", finding) for finding in update.get("research_findings", [])]
    elif node == "analyst":
        events += [sse("chart", chart) for chart in update.get("charts", [])]
        events.append(sse("insights", {"items": update.get("insights", [])}))
    elif node == "critic":
        events.append(
            sse(
                "review",
                {
                    "approved": bool(update.get("review_approved")),
                    "issues": update.get("review_issues", []),
                    "revision": update.get("revision_count", 0),
                },
            )
        )
    return events


def token_text(chunk: Any) -> str:
    if isinstance(chunk, AIMessageChunk):
        return chunk.text
    return ""


async def stream_run(
    graph: Any, graph_input: Any, config: RunnableConfig, run_id: str | None = None
) -> AsyncIterator[Event]:
    """Run the graph and yield SSE events. Always ends with `done`."""
    configurable = config.get("configurable") or {}
    yield sse(
        "run_start",
        {"thread_id": configurable.get("thread_id"), "run_id": run_id or uuid.uuid4().hex},
    )

    interrupted = False
    report = ""
    sources: list[Source] = []
    try:
        async for namespace, mode, payload in graph.astream(
            graph_input,
            config,
            stream_mode=["updates", "messages", "custom"],
            subgraphs=True,
        ):
            if mode == "custom":
                if isinstance(payload, dict) and payload.get("event") in (
                    "agent_start",
                    "agent_end",
                ):
                    data = {k: v for k, v in payload.items() if k != "event"}
                    yield sse(payload["event"], data)
            elif mode == "messages":
                chunk, metadata = payload
                if metadata.get("langgraph_node") == "writer" and (text := token_text(chunk)):
                    yield sse("token", {"text": text})
            elif mode == "updates" and not namespace:  # root graph only
                for node, update in payload.items():
                    if node == "__interrupt__":
                        interrupted = True
                        for item in update:
                            yield sse("interrupt", item.value)
                        continue
                    update = update or {}
                    report = update.get("final_report") or report
                    for finding in update.get("research_findings", []):
                        sources = merge_sources(sources, finding.get("sources", []))
                    for event in update_events(node, update):
                        yield event

        if not interrupted and report:
            if getattr(graph, "checkpointer", None) is not None:
                values = (await graph.aget_state(config)).values
                sources = current_turn(values, "sources")
            yield sse("final", {"report": report, "sources": sources})
    except Exception as exc:  # the stream must end cleanly; the client gets the message
        logger.exception("stream_run failed")
        yield sse("error", {"message": f"{type(exc).__name__}: {exc}", "recoverable": False})
    yield sse("done", {})
