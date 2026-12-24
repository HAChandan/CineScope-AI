"""Memory and human-in-the-loop tests (Phase B9).

Offline tests use scripted LLMs, a fake SQL agent and LangGraph's in-memory checkpointer.
The `db` tests use the real Postgres checkpointer in `cinescope_app`.
"""

import uuid
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents import critic_agent, supervisor, writer_agent
from app.agents.schemas import CriticVerdict, Plan, RouteDecision
from app.agents.state import CANCELLED_REPORT, recent_history
from app.agents.supervisor import needs_from_steps, parse_decision, require_approval
from app.config import get_settings
from app.db.connection import Pools
from app.graph import builder
from app.graph.builder import build_graph, make_input, run_config
from app.memory.checkpointer import create_checkpointer, make_title, upsert_thread

# ---- pure helpers ----


def test_recent_history_keeps_last_pairs_and_skips_current_question() -> None:
    messages = [HumanMessage(f"q{n}") if n % 2 == 0 else AIMessage(f"a{n}") for n in range(10)]
    messages.append(HumanMessage("current"))
    history = recent_history({"messages": messages})
    assert history.count("User:") == 3
    assert "q4" in history and "a9" in history and "current" not in history and "q2" not in history


def test_recent_history_drops_sources_and_cancelled_turns() -> None:
    messages = [
        HumanMessage("revenue per store?"),
        AIMessage("## Summary\nStore 2 earned most.\n\n## Sources\n- [1] x"),
        HumanMessage("cancel me"),
        AIMessage(CANCELLED_REPORT),
        HumanMessage("now only store 2"),
    ]
    history = recent_history({"messages": messages})
    assert "Store 2 earned most." in history and "## Sources" not in history
    assert "cancel me" not in history
    assert recent_history({"messages": [HumanMessage("first")]}) == ""


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("approve", ("approve", [])),
        ({"decision": "APPROVE"}, ("approve", [])),
        (
            {"decision": "edit", "plan": [" Count films ", "", "Write"]},
            ("edit", ["Count films", "Write"]),
        ),
        ({"decision": "edit", "plan": []}, ("reject", [])),
        ({"decision": "reject"}, ("reject", [])),
        ({"decision": "maybe"}, ("reject", [])),
        (None, ("reject", [])),
    ],
)
def test_parse_decision(value: Any, expected: tuple[str, list[str]]) -> None:
    assert parse_decision(value) == expected


def test_needs_from_steps() -> None:
    assert needs_from_steps(["Query the database for revenue", "Write"], ["research"]) == ["sql"]
    steps = ["Search the web for market trends", "Compare and chart them"]
    assert needs_from_steps(steps, []) == ["research", "analysis"]
    assert needs_from_steps(["Write the report"], ["sql"]) == ["sql"]


def test_require_approval_uses_config_then_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "require_plan_approval_default", True)
    assert require_approval({"configurable": {"require_approval": False}}) is False
    assert require_approval({"configurable": {}}) is True
    assert require_approval(None) is True


def test_make_title() -> None:
    assert make_title("  How   many films? ") == "How many films?"
    long = make_title("x" * 100)
    assert len(long) == 60 and long.endswith("…")
    assert make_title("   ") == "New chat"


def test_run_config() -> None:
    assert run_config() == {"recursion_limit": builder.RECURSION_LIMIT}
    config = run_config("t1", require_approval=True)
    assert config["configurable"] == {"thread_id": "t1", "require_approval": True}


# ---- whole graph with scripted LLMs ----


class Orchestrator:
    """Scripted planner + supervisor. Records every prompt it sees."""

    def __init__(self) -> None:
        self.plans = 0
        self.prompts: list[str] = []

    def with_structured_output(self, schema: type) -> "Orchestrator":
        self.schema = schema
        return self

    async def ainvoke(self, messages: Any) -> Any:
        self.prompts.append("\n".join(m.content for m in messages))
        if self.schema is Plan:
            self.plans += 1
            return Plan(
                steps=["Query revenue", "Research trends", "Write"],
                needs_sql=True,
                needs_research=True,
                needs_analysis=False,
            )
        return RouteDecision(next_agent="writer", task="Write the report.", reasoning="enough")


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> Orchestrator:
    orchestrator = Orchestrator()

    class Writer:
        calls = 0

        async def ainvoke(self, messages: Any) -> AIMessage:
            Writer.calls += 1
            return AIMessage(f"## Summary\nAnswer {Writer.calls}.")

    class Critic:
        def with_structured_output(self, schema: type) -> "Critic":
            return self

        async def ainvoke(self, messages: Any) -> CriticVerdict:
            return CriticVerdict(approved=True)

    monkeypatch.setattr(supervisor, "_llm", lambda: orchestrator)
    monkeypatch.setattr(writer_agent, "_llm", Writer)
    monkeypatch.setattr(critic_agent, "_llm", Critic)
    return orchestrator


async def run(graph: Any, graph_input: Any, config: dict[str, Any]) -> list[str]:
    path: list[str] = []
    async for update in graph.astream(graph_input, config, stream_mode="updates"):
        path.extend(node for node in update if node != "__interrupt__")
    return path


async def test_follow_up_sees_earlier_turn(scripted: Orchestrator) -> None:
    graph = build_graph(InMemorySaver())
    config = run_config("t-follow", require_approval=False)
    await run(graph, make_input("What is the revenue per store?"), config)
    scripted.prompts.clear()
    await run(graph, make_input("Now only store 2"), config)

    planner_prompt = scripted.prompts[0]
    assert "Earlier in this conversation" in planner_prompt
    assert "What is the revenue per store?" in planner_prompt and "Answer 1." in planner_prompt
    values = (await graph.aget_state(config)).values
    assert [m.type for m in values["messages"]] == ["human", "ai", "human", "ai"]
    assert values["question"] == "Now only store 2"


async def test_approval_pauses_then_approve_continues(scripted: Orchestrator) -> None:
    graph = build_graph(InMemorySaver())
    config = run_config("t-approve", require_approval=True)

    path = await run(graph, make_input("Is horror trending?"), config)
    assert path == ["planner"]
    snapshot = await graph.aget_state(config)
    assert snapshot.next == ("approval_gate",)
    assert snapshot.interrupts[0].value == {
        "type": "plan_approval",
        "plan": ["Query revenue", "Research trends", "Write"],
    }

    path = await run(graph, Command(resume={"decision": "approve"}), config)
    assert path == ["approval_gate", "supervisor", "writer", "critic"]
    assert scripted.plans == 1  # resuming re-ran the gate, not the planner's LLM call
    values = (await graph.aget_state(config)).values
    assert values["plan_approved"] is True and values["final_report"] == "## Summary\nAnswer 1."


async def test_edit_replaces_plan_and_needs(scripted: Orchestrator) -> None:
    graph = build_graph(InMemorySaver())
    config = run_config("t-edit", require_approval=True)
    await run(graph, make_input("Is horror trending?"), config)
    edited = {"decision": "edit", "plan": ["Query the database for horror rentals", "Write"]}
    await run(graph, Command(resume=edited), config)

    values = (await graph.aget_state(config)).values
    assert values["plan"] == ["Query the database for horror rentals", "Write"]
    assert values["plan_needs"] == ["sql"] and values["plan_edited"] is True
    supervisor_prompt = scripted.prompts[-1]
    assert "The user edited and approved this plan" in supervisor_prompt
    assert "horror rentals" in supervisor_prompt


async def test_reject_ends_cleanly(scripted: Orchestrator) -> None:
    graph = build_graph(InMemorySaver())
    config = run_config("t-reject", require_approval=True)
    await run(graph, make_input("Is horror trending?"), config)
    path = await run(graph, Command(resume={"decision": "reject"}), config)

    assert path == ["approval_gate"]
    snapshot = await graph.aget_state(config)
    assert snapshot.next == () and not snapshot.interrupts
    assert snapshot.values["final_report"] == CANCELLED_REPORT
    assert snapshot.values["messages"][-1].content == CANCELLED_REPORT

    # The thread stays usable: the next question runs normally and starts a fresh turn.
    path = await run(graph, make_input("How many films?"), run_config("t-reject", False))
    assert path[-2:] == ["writer", "critic"]
    assert (await graph.aget_state(config)).values["plan_approved"] is True


async def test_no_approval_by_default(
    scripted: Orchestrator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "require_plan_approval_default", False)
    graph = build_graph(InMemorySaver())
    path = await run(graph, make_input("How many films?"), run_config("t-default"))
    assert path == ["planner", "approval_gate", "supervisor", "writer", "critic"]


# ---- Postgres checkpointer ----


@pytest.mark.db
async def test_postgres_checkpointer_persists_threads(
    db_pools: Pools, scripted: Orchestrator
) -> None:
    thread_id = f"test-{uuid.uuid4().hex}"
    try:
        checkpointer = await create_checkpointer(db_pools.app)
        config = run_config(thread_id, require_approval=True)
        await run(build_graph(checkpointer), make_input("Is horror trending?"), config)

        # A new graph and checkpointer object (as after a restart) sees the paused thread.
        fresh = build_graph(await create_checkpointer(db_pools.app))
        snapshot = await fresh.aget_state(config)
        assert snapshot.interrupts and snapshot.values["question"] == "Is horror trending?"
        await run(fresh, Command(resume="approve"), config)
        assert (await fresh.aget_state(config)).values["final_report"].startswith("## Summary")

        async with db_pools.app.connection() as conn:
            cur = await conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename IN "
                "('checkpoints', 'checkpoint_writes', 'checkpoint_blobs', 'threads')"
            )
            assert len(await cur.fetchall()) == 4
    finally:
        await checkpointer.adelete_thread(thread_id)


@pytest.mark.db
async def test_upsert_thread_titles_and_touches(db_pools: Pools) -> None:
    await create_checkpointer(db_pools.app)
    thread_id = f"test-{uuid.uuid4().hex}"
    try:
        created = await upsert_thread(db_pools.app, thread_id)
        assert created["title"] == "New chat"
        titled = await upsert_thread(db_pools.app, thread_id, "Revenue per store?")
        assert titled["title"] == "Revenue per store?"
        again = await upsert_thread(db_pools.app, thread_id, "Now only store 2")
        assert again["title"] == "Revenue per store?"
        assert again["updated_at"] >= titled["updated_at"] >= created["created_at"]
    finally:
        async with db_pools.app.connection() as conn:
            await conn.execute("DELETE FROM threads WHERE thread_id = %s", (thread_id,))
