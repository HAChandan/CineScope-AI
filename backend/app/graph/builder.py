"""The main LangGraph graph: every agent connected with routing and cycles.

    START -> planner -> approval_gate --(route_after_approval)--> approved: supervisor
                                                                  | cancelled: END
    supervisor --(route_from_supervisor)--> sql_agent | research_agent | analyst | writer
    sql_agent / research_agent / analyst -> supervisor                     (cycle)
    writer -> critic
    critic --(route_from_critic)--> approved: END | revise: writer        (cycle)

The `planner` runs once per question (turn): it tags the turn, plans, and resets the
per-turn fields (see `app.agents.state`). The `approval_gate` pauses the run for the user's
approval when `configurable.require_approval` is true (it needs a checkpointer).

With a checkpointer, every run needs `configurable.thread_id`: the thread's state (earlier
questions, answers and results) is loaded before the run and saved after every step.
"""

from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer

from app.agents.analyst_agent import analyst_node
from app.agents.critic_agent import critic_node, route_from_critic
from app.agents.research_agent import research_agent_node
from app.agents.sql_agent import sql_agent_node
from app.agents.state import AgentState
from app.agents.supervisor import (
    approval_gate_node,
    planner_node,
    route_after_approval,
    route_from_supervisor,
    supervisor_node,
)
from app.agents.writer_agent import writer_node
from app.graph.streaming import instrument

RECURSION_LIMIT = 50  # LangGraph super-steps per run; a safety net above the agent limits


def build_graph(checkpointer: Checkpointer = None) -> CompiledStateGraph:
    g = StateGraph(AgentState)
    # Agent nodes report agent_start / agent_end on the custom stream (app.graph.streaming).
    g.add_node("planner", instrument("planner", planner_node))
    g.add_node("approval_gate", approval_gate_node)
    g.add_node("supervisor", instrument("supervisor", supervisor_node))
    g.add_node("sql_agent", instrument("sql_agent", sql_agent_node))
    g.add_node("research_agent", instrument("research_agent", research_agent_node))
    g.add_node("analyst", instrument("analyst", analyst_node))
    g.add_node("writer", instrument("writer", writer_node))
    g.add_node("critic", instrument("critic", critic_node))

    g.add_edge(START, "planner")
    g.add_edge("planner", "approval_gate")
    g.add_conditional_edges(
        "approval_gate", route_after_approval, {"approved": "supervisor", "cancelled": END}
    )
    g.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "sql_agent": "sql_agent",
            "research_agent": "research_agent",
            "analyst": "analyst",
            "writer": "writer",
        },
    )
    g.add_edge("sql_agent", "supervisor")
    g.add_edge("research_agent", "supervisor")
    g.add_edge("analyst", "supervisor")
    g.add_edge("writer", "critic")
    g.add_conditional_edges("critic", route_from_critic, {"approved": END, "revise": "writer"})
    return g.compile(checkpointer=checkpointer, name="cinescope")


def make_input(question: str) -> AgentState:
    """Graph input for a new question: the question plus the user's message."""
    return {"question": question, "messages": [HumanMessage(question)]}


def run_config(
    thread_id: str | None = None, require_approval: bool | None = None, **configurable: Any
) -> dict[str, Any]:
    """Run config: recursion limit, thread id and the approval switch.

    `require_approval=None` uses `REQUIRE_PLAN_APPROVAL_DEFAULT`.
    """
    if require_approval is not None:
        configurable["require_approval"] = require_approval
    if thread_id is not None:
        configurable["thread_id"] = thread_id
    config: dict[str, Any] = {"recursion_limit": RECURSION_LIMIT}
    if configurable:
        config["configurable"] = configurable
    return config


def resume_config(thread_id: str) -> dict[str, Any]:
    """Config for answering a plan approval with `Command(resume=...)`.

    A node that resumes runs again from the top, so the approval gate checks
    `require_approval` again: it must stay on, or the gate would skip the `interrupt()` and
    approve without reading the user's decision.
    """
    return run_config(thread_id, require_approval=True)
