"""Rebuild a thread's turns from its checkpoints (for `GET /api/threads/{id}`).

The latest state holds every turn's accumulated items (`sql_results`, `research_findings`,
`charts`, `sources`), each tagged with its `turn_id`. The replaced fields (`question`, `plan`,
`insights`, `final_report`) only hold the latest turn, so for older turns they are read from
the newest checkpoint of that turn in the history.

When a new question arrives, LangGraph writes an "input" checkpoint and then a "loop"
checkpoint whose next node is `planner`. Both already hold the new question but still the
previous turn's id, so they are skipped.
"""

from typing import Any

from langchain_core.runnables import RunnableConfig

TURN_LISTS = ("sql_results", "research_findings", "charts", "sources")


async def build_turns(graph: Any, config: RunnableConfig) -> tuple[list[dict[str, Any]], Any]:
    """The thread's turns, oldest first, and its pending interrupt value (or None)."""
    latest = await graph.aget_state(config)
    values = latest.values or {}
    if not values:
        return [], None

    per_turn: dict[str, dict[str, Any]] = {}
    order: list[str] = []  # newest first while walking the history
    async for snapshot in graph.aget_state_history(config):
        if (snapshot.metadata or {}).get("source") == "input" or "planner" in snapshot.next:
            continue
        snap = snapshot.values or {}
        turn_id = snap.get("turn_id")
        if not turn_id or turn_id in per_turn:
            continue
        order.append(turn_id)
        per_turn[turn_id] = {
            "question": snap.get("question", ""),
            "plan": list(snap.get("plan", [])),
            "insights": list(snap.get("insights", [])),
            "final_report": snap.get("final_report", ""),
        }

    turns = []
    for turn_id in reversed(order):
        turn = per_turn[turn_id]
        for key in TURN_LISTS:
            turn[key] = [item for item in values.get(key, []) if item.get("turn_id") == turn_id]
        turns.append(turn)

    pending = latest.interrupts[0].value if latest.interrupts else None
    return turns, pending
