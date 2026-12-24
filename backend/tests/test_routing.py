"""Routing tests for the main graph: routers, supervisor guards and per-turn handling.

No LLM or database: decisions come from hand-made states, and the full-graph tests use
scripted LLMs and fake workers.
"""

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.agents import critic_agent, research_agent, supervisor, writer_agent
from app.agents.critic_agent import route_from_critic
from app.agents.schemas import CriticVerdict, Plan, RouteDecision
from app.agents.state import AgentState, SQLResult, current_turn, merge_sources
from app.agents.supervisor import (
    apply_guards,
    fallback_route,
    planner_node,
    route_from_supervisor,
)
from app.config import get_settings
from app.graph.builder import build_graph, make_input, run_config

TURN = "turn-2"


def sql(task: str = "count films", error: str | None = None, turn: str = TURN) -> SQLResult:
    return SQLResult(
        task=task,
        sql="SELECT 1",
        columns=["n"],
        rows=[] if error else [[1000]],
        row_count=0 if error else 1,
        summary="" if error else "1000 films.",
        error=error,
        turn_id=turn,
    )


def state(**overrides: Any) -> AgentState:
    base: AgentState = {
        "question": "Which categories earn the most, and are they trending?",
        "turn_id": TURN,
        "plan_needs": ["sql", "research", "analysis"],
        "steps_taken": 1,
        "next_agent": "",
        "next_task": "",
        "sql_results": [],
        "research_findings": [],
        "insights": [],
    }
    return base | overrides  # type: ignore[return-value]


def decision(agent: str, task: str = "do it") -> RouteDecision:
    return RouteDecision(next_agent=agent, task=task, reasoning="test")  # type: ignore[arg-type]


# ---- routers ----


@pytest.mark.parametrize("agent", ["sql_agent", "research_agent", "analyst", "writer"])
def test_route_from_supervisor_follows_next_agent(agent: str) -> None:
    assert route_from_supervisor({"next_agent": agent}) == agent


@pytest.mark.parametrize("agent", ["", "critic", "planner", "unknown"])
def test_route_from_supervisor_defaults_to_writer(agent: str) -> None:
    assert route_from_supervisor({"next_agent": agent}) == "writer"


def test_route_from_critic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_revisions", 2)
    assert route_from_critic({"review_approved": True, "revision_count": 1}) == "approved"
    assert route_from_critic({"review_approved": False, "revision_count": 1}) == "revise"
    assert route_from_critic({"review_approved": False, "revision_count": 3}) == "approved"


# ---- guards ----


def test_guard_passes_a_normal_decision() -> None:
    d = decision("research_agent", "streaming genre trends")
    assert apply_guards(state(), d) == d


def test_guard_step_limit_forces_writer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_supervisor_steps", 8)
    assert apply_guards(state(steps_taken=7), decision("sql_agent")).next_agent == "writer"
    assert apply_guards(state(steps_taken=6), decision("sql_agent")).next_agent == "sql_agent"


def test_guard_analyst_needs_sql_data() -> None:
    out = apply_guards(state(), decision("analyst"))
    assert out.next_agent == "sql_agent"
    assert out.task == state()["question"]


def test_guard_analyst_gives_up_after_failed_sql() -> None:
    failed = [sql(error="boom") for _ in range(supervisor.MAX_SQL_ATTEMPTS_PER_TURN)]
    assert apply_guards(state(sql_results=failed), decision("analyst")).next_agent == "writer"


def test_guard_analyst_allowed_with_sql_data() -> None:
    assert apply_guards(state(sql_results=[sql()]), decision("analyst")).next_agent == "analyst"


def test_guard_old_turn_sql_does_not_count() -> None:
    old = [sql(turn="turn-1")]
    assert apply_guards(state(sql_results=old), decision("analyst")).next_agent == "sql_agent"


def test_guard_blocks_same_agent_same_task_twice() -> None:
    s = state(next_agent="sql_agent", next_task="Count films", sql_results=[sql()])
    out = apply_guards(s, decision("sql_agent", "  count FILMS "))
    assert out.next_agent != "sql_agent"
    assert out.next_agent == "research_agent"  # next unmet need of the plan


def test_guard_allows_same_agent_with_a_new_task() -> None:
    s = state(next_agent="sql_agent", next_task="Count films", sql_results=[sql()])
    assert apply_guards(s, decision("sql_agent", "Revenue by store")).next_agent == "sql_agent"


# ---- deterministic fallback ----


def test_fallback_route_follows_plan_needs() -> None:
    assert fallback_route(state()).next_agent == "sql_agent"
    s = state(sql_results=[sql()])
    assert fallback_route(s).next_agent == "research_agent"
    s = state(sql_results=[sql()], research_findings=[{"task": "t", "summary": "s", "sources": []}])
    assert fallback_route(s).next_agent == "analyst"
    assert fallback_route(s | {"insights": ["x"]}).next_agent == "writer"


def test_fallback_route_sql_only_plan() -> None:
    s = state(plan_needs=["sql"], sql_results=[sql()])
    assert fallback_route(s).next_agent == "writer"


# ---- per-turn handling ----


def test_current_turn_filters_by_turn_id() -> None:
    s = state(sql_results=[sql("old", turn="turn-1"), sql("new"), {"task": "untagged"}])
    assert [r["task"] for r in current_turn(s, "sql_results")] == ["new", "untagged"]
    assert len(current_turn({"sql_results": [sql(turn="a"), sql(turn="b")]}, "sql_results")) == 2


def test_merge_sources_keeps_same_url_in_a_new_turn() -> None:
    first = [{"title": "t", "url": "https://a.com", "turn_id": "turn-1"}]
    again = [{"title": "t", "url": "https://a.com", "turn_id": "turn-2"}]
    assert len(merge_sources(first, again)) == 2
    assert len(merge_sources(first, first)) == 1


class ScriptedPlanner:
    def with_structured_output(self, schema: type) -> "ScriptedPlanner":
        return self

    async def ainvoke(self, messages: Any) -> Plan:
        return Plan(
            steps=["Count films", "Write"],
            needs_sql=True,
            needs_research=False,
            needs_analysis=False,
        )


async def test_planner_starts_a_fresh_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(supervisor, "_llm", ScriptedPlanner)
    leftover = state(
        final_report="old report", insights=["old"], revision_count=2, review_approved=True
    )
    out = await planner_node(leftover)
    assert out["turn_id"] != TURN and len(out["turn_id"]) == 32
    assert out["plan"] == ["Count films", "Write"]
    assert out["plan_needs"] == ["sql"]
    assert out["steps_taken"] == 0 and out["final_report"] == "" and out["insights"] == []
    assert out["revision_count"] == 0 and out["review_approved"] is False


# ---- whole graph with scripted LLMs and a fake worker ----


class ScriptedOrchestrator:
    """Plan needs research; the supervisor asks for research every time (new task each time)."""

    def __init__(self) -> None:
        self.routes = 0

    def with_structured_output(self, schema: type) -> "ScriptedOrchestrator":
        self.schema = schema
        return self

    async def ainvoke(self, messages: Any) -> Any:
        if self.schema is Plan:
            return Plan(
                steps=["Research", "Write"],
                needs_sql=False,
                needs_research=True,
                needs_analysis=False,
            )
        self.routes += 1
        return decision("research_agent", f"research angle {self.routes}")


async def run_graph(monkeypatch: pytest.MonkeyPatch, orchestrator: Any) -> list[str]:
    async def fake_research(task: str) -> Any:
        return {
            "task": task,
            "summary": "Trend [1].",
            "sources": [{"title": "T", "url": f"https://x.com/{task}"}],
        }

    class Writer:
        async def ainvoke(self, messages: Any) -> AIMessage:
            return AIMessage("## Summary\nDone [1].")

    class Critic:
        def with_structured_output(self, schema: type) -> "Critic":
            return self

        async def ainvoke(self, messages: Any) -> CriticVerdict:
            return CriticVerdict(approved=True)

    monkeypatch.setattr(supervisor, "_llm", lambda: orchestrator)
    monkeypatch.setattr(research_agent, "research", fake_research)
    monkeypatch.setattr(writer_agent, "_llm", Writer)
    monkeypatch.setattr(critic_agent, "_llm", Critic)

    path: list[str] = []
    graph = build_graph()
    async for update in graph.astream(
        make_input("Is horror trending?"), run_config(), stream_mode="updates"
    ):
        path.extend(update)
    return path


async def test_graph_never_exceeds_max_supervisor_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_supervisor_steps", 5)
    path = await run_graph(monkeypatch, ScriptedOrchestrator())

    assert path.count("supervisor") == 5
    assert path.count("research_agent") == 4  # steps 1-4; step 5 is forced to the writer
    assert path[-2:] == ["writer", "critic"]


async def test_graph_report_is_one_message_per_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    orchestrator = ScriptedOrchestrator()
    monkeypatch.setattr(get_settings(), "max_supervisor_steps", 3)
    monkeypatch.setattr(supervisor, "_llm", lambda: orchestrator)
    graph = build_graph()

    async def fake_research(task: str) -> Any:
        return {
            "task": task,
            "summary": "Trend [1].",
            "sources": [{"title": "T", "url": "https://x.com"}],
        }

    class Writer:
        calls = 0

        async def ainvoke(self, messages: Any) -> AIMessage:
            Writer.calls += 1
            return AIMessage(f"## Summary\nDraft {Writer.calls} [1].")

    verdicts = iter([CriticVerdict(approved=False, issues=["fix"]), CriticVerdict(approved=True)])

    class Critic:
        def with_structured_output(self, schema: type) -> "Critic":
            return self

        async def ainvoke(self, messages: Any) -> CriticVerdict:
            return next(verdicts)

    monkeypatch.setattr(research_agent, "research", fake_research)
    monkeypatch.setattr(writer_agent, "_llm", Writer)
    monkeypatch.setattr(critic_agent, "_llm", Critic)

    out = await graph.ainvoke(make_input("Is horror trending?"), run_config())

    assert Writer.calls == 2
    # Human question + exactly one AI answer: the revision replaced the first draft (same id).
    assert [m.type for m in out["messages"]] == ["human", "ai"]
    assert "Draft 2" in out["messages"][-1].content
    assert all(f["turn_id"] == out["turn_id"] for f in out["research_findings"])
    assert all(s["turn_id"] == out["turn_id"] for s in out["sources"])


def test_fallback_route_uses_matching_plan_step() -> None:
    plan = ["Query the database for rentals per store.", "Search the web for rental trends."]
    s = state(plan=plan)
    assert fallback_route(s).task == plan[0]
    assert fallback_route(s | {"sql_results": [sql()]}).task == plan[1]
    assert fallback_route(state(plan=["Write it"])).task == state()["question"]


# ---- an edited plan is binding ----


@pytest.mark.parametrize("agent", ["research_agent", "analyst"])
def test_edited_plan_blocks_agents_it_does_not_need(agent: str) -> None:
    edited = state(plan_edited=True, plan_needs=["sql"], sql_results=[sql()])
    assert apply_guards(edited, decision(agent)).next_agent == "writer"


def test_edited_plan_redirects_to_work_it_still_needs() -> None:
    edited = state(plan_edited=True, plan_needs=["sql", "analysis"], plan=["Count films"])
    out = apply_guards(edited, decision("research_agent", "streaming trends"))
    assert (out.next_agent, out.task) == ("sql_agent", "Count films")


def test_edited_plan_allows_what_it_includes() -> None:
    edited = state(plan_edited=True, plan_needs=["sql", "research"])
    assert apply_guards(edited, decision("research_agent")).next_agent == "research_agent"


def test_unedited_plan_keeps_the_llm_choice() -> None:
    # Without an edit the planner's needs are only a hint: the LLM may add research.
    assert apply_guards(state(plan_needs=["sql"]), decision("research_agent")).next_agent == (
        "research_agent"
    )


def test_needs_from_steps_reads_database_wording() -> None:
    steps = ["Find the top 3 film categories by total revenue.", "Write the final report."]
    assert supervisor.needs_from_steps(steps, ["sql", "research"]) == ["sql"]
