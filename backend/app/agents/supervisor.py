"""Planner and Supervisor: the orchestration layer of the main graph.

`planner_node` runs once at the start of every turn (every new question):
- creates a new `turn_id` (results of this turn are tagged with it),
- makes a `Plan` with structured output,
- resets the per-turn fields (insights, report, review, counters).

`supervisor_node` runs before every worker. It asks the LLM for a `RouteDecision` based on
the plan and what this turn has produced so far, then applies guards in code:
- the step limit (`MAX_SUPERVISOR_STEPS`) forces the writer,
- the analyst can't run before a successful SQL result,
- the same agent with the same task can't run twice in a row.

`approval_gate_node` sits between them (human in the loop). When the run's config has
`configurable.require_approval` true, it pauses the graph with `interrupt()` and waits for
`{"decision": "approve" | "edit" | "reject", "plan": [...]}` (sent with `Command(resume=...)`).
A node that resumes runs again from the top, so the gate does no LLM work of its own: the
plan was made in the `planner` node before it.

`route_from_supervisor` is the conditional edge: it reads `next_agent`.
"""

import logging
import re
import uuid
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt
from pydantic import ValidationError

from app.agents import prompts
from app.agents.schemas import Plan, RouteDecision
from app.agents.state import CANCELLED_REPORT, AgentState, current_turn, recent_history
from app.config import get_settings
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)

WorkerName = Literal["sql_agent", "research_agent", "analyst", "writer"]
WORKERS: tuple[WorkerName, ...] = ("sql_agent", "research_agent", "analyst", "writer")
MAX_SQL_ATTEMPTS_PER_TURN = 3  # failed SQL agent runs before the guards give up on SQL


def _llm() -> BaseChatModel:
    return get_llm()


def conversation_history(state: AgentState) -> str:
    """Prompt section with the thread's last 3 question/answer pairs ("" for a first question)."""
    history = recent_history(state)
    return prompts.CONVERSATION_HISTORY.format(history=history) if history else ""


# ---------------------------------------------------------------------------------------
# Planner
# ---------------------------------------------------------------------------------------


def plan_needs(plan: Plan) -> list[str]:
    needs = [
        name
        for name, needed in (
            ("sql", plan.needs_sql),
            ("research", plan.needs_research),
            ("analysis", plan.needs_analysis),
        )
        if needed
    ]
    return needs


async def make_plan(question: str, history: str = "") -> Plan:
    system = prompts.PLANNER_PROMPT.format(agents=prompts.AGENT_DESCRIPTIONS, history=history)
    try:
        plan = await (
            _llm()
            .with_structured_output(Plan)
            .ainvoke([SystemMessage(system), HumanMessage(f"Question: {question}")])
        )
        assert isinstance(plan, Plan)
        return plan
    except Exception:
        logger.exception("planner: LLM failed; using a default plan")
        return Plan(
            steps=["Query the database for the data the question asks about.", "Write the answer."],
            needs_sql=True,
            needs_research=False,
            needs_analysis=False,
        )


def turn_reset() -> AgentState:
    """Replaced fields that must start empty for a new question."""
    return {
        "steps_taken": 0,
        "plan_approved": False,
        "plan_edited": False,
        "next_agent": "",
        "next_task": "",
        "insights": [],
        "final_report": "",
        "review_feedback": "",
        "revision_count": 0,
        "review_approved": False,
        "review_issues": [],
    }


async def planner_node(state: AgentState) -> AgentState:
    question = state.get("question", "")
    turn_id = uuid.uuid4().hex
    logger.info("planner: new turn %s for %r", turn_id[:8], question)
    plan = await make_plan(question, conversation_history(state))
    logger.info("planner: needs=%s steps=%s", plan_needs(plan), plan.steps)
    return {"turn_id": turn_id, "plan": plan.steps, "plan_needs": plan_needs(plan), **turn_reset()}


# ---------------------------------------------------------------------------------------
# Approval gate (human in the loop)
# ---------------------------------------------------------------------------------------

Decision = Literal["approve", "edit", "reject"]

_NEED_KEYWORDS = {
    "sql": (
        r"\b(database|query|queries|sql|count|revenue|rentals?|payments?|customers?|stores?"
        r"|films?|categor(?:y|ies)|actors?|inventory)\b"
    ),
    "research": r"\b(research|web|search|market|trends?|news|competitors?|industry|online)\b",
    "analysis": r"\b(analy[sz]e|analysis|charts?|compare|comparison|visuali[sz]e|insights?)\b",
}


def require_approval(config: RunnableConfig | None) -> bool:
    configurable = (config or {}).get("configurable") or {}
    value = configurable.get("require_approval")
    return get_settings().require_plan_approval_default if value is None else bool(value)


def needs_from_steps(steps: list[str], fallback: list[str]) -> list[str]:
    """Which kinds of work an edited plan asks for (keyword match; `fallback` if none match)."""
    text = " ".join(steps).lower()
    needs = [need for need, pattern in _NEED_KEYWORDS.items() if re.search(pattern, text)]
    return needs or fallback


def parse_decision(value: Any) -> tuple[Decision, list[str]]:
    """Normalize the resume value: a dict `{"decision": ..., "plan": [...]}` or a bare string.

    Anything unclear is a rejection: nothing runs that the user didn't approve.
    """
    if isinstance(value, str):
        value = {"decision": value}
    if not isinstance(value, dict):
        logger.warning("approval: unexpected resume value %r -> reject", value)
        return "reject", []
    decision = str(value.get("decision", "")).strip().lower()
    if decision == "approve":
        return "approve", []
    if decision == "edit":
        try:
            raw = [str(step) for step in value.get("plan") or []]
            steps = Plan(
                steps=raw, needs_sql=False, needs_research=False, needs_analysis=False
            ).steps
        except (ValidationError, TypeError):
            steps = []
        if steps:
            return "edit", steps
        logger.warning("approval: edit without any plan steps -> reject")
    elif decision != "reject":
        logger.warning("approval: unknown decision %r -> reject", decision)
    return "reject", []


def cancelled_update(state: AgentState) -> AgentState:
    turn_id = state.get("turn_id") or "single"
    return {
        "plan_approved": False,
        "final_report": CANCELLED_REPORT,
        "messages": [AIMessage(CANCELLED_REPORT, id=f"report-{turn_id}")],
    }


async def approval_gate_node(state: AgentState, config: RunnableConfig) -> AgentState:
    if not require_approval(config):
        return {"plan_approved": True}

    # Pauses here on the first run. On resume the node runs again from the top and
    # `interrupt()` returns the user's decision instead. (So a resume must keep
    # require_approval on: see `app.graph.builder.resume_config`.)
    value = interrupt({"type": "plan_approval", "plan": state.get("plan", [])})
    decision, steps = parse_decision(value)
    logger.info("approval: %s", decision)
    if decision == "approve":
        return {"plan_approved": True}
    if decision == "edit":
        return {
            "plan_approved": True,
            "plan_edited": True,
            "plan": steps,
            "plan_needs": needs_from_steps(steps, state.get("plan_needs", [])),
        }
    return cancelled_update(state)


def route_after_approval(state: AgentState) -> Literal["approved", "cancelled"]:
    return "approved" if state.get("plan_approved") else "cancelled"


# ---------------------------------------------------------------------------------------
# Supervisor
# ---------------------------------------------------------------------------------------


def _truncate(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def describe_progress(state: AgentState) -> str:
    """What the current turn has produced so far, for the supervisor prompt."""
    lines = []
    for r in current_turn(state, "sql_results"):
        if r.get("error"):
            lines.append(f"- sql_agent: {r['task']!r} FAILED: {_truncate(r['error'], 160)}")
        else:
            summary = _truncate(r["summary"], 240)
            lines.append(f"- sql_agent: {r['task']!r} -> {r['row_count']} row(s). {summary}")
    for f in current_turn(state, "research_findings"):
        lines.append(
            f"- research_agent: {f['task']!r} -> {len(f['sources'])} source(s). "
            f"{_truncate(f['summary'], 240)}"
        )
    if state.get("insights"):
        charts = len(current_turn(state, "charts"))
        lines.append(f"- analyst: {len(state['insights'])} insight(s), {charts} chart(s).")
    return "\n".join(lines) or "Nothing yet."


def plan_step(state: AgentState, need: str) -> str:
    """The plan step for a kind of work (keyword match), else the user's question."""
    for step in state.get("plan", []):
        if re.search(_NEED_KEYWORDS[need], step.lower()):
            return step
    return state.get("question", "")


def fallback_route(state: AgentState) -> RouteDecision:
    """Deterministic next step from the plan's needs (used when the LLM is unavailable).

    Each worker gets the matching plan step as its task (the user's question if no step
    matches), so an edited plan is still followed when the LLM is down.
    """
    needs = state.get("plan_needs", [])
    sql = current_turn(state, "sql_results")
    ok_sql = [r for r in sql if not r.get("error")]
    failed_sql = len(sql) - len(ok_sql)

    if "sql" in needs and not ok_sql and failed_sql < MAX_SQL_ATTEMPTS_PER_TURN:
        return RouteDecision(
            next_agent="sql_agent", task=plan_step(state, "sql"), reasoning="Plan needs data."
        )
    if "research" in needs and not current_turn(state, "research_findings"):
        return RouteDecision(
            next_agent="research_agent",
            task=plan_step(state, "research"),
            reasoning="Plan needs web research.",
        )
    if "analysis" in needs and ok_sql and not state.get("insights"):
        return RouteDecision(
            next_agent="analyst",
            task="Analyze the database results.",
            reasoning="Plan needs analysis.",
        )
    return RouteDecision(next_agent="writer", task="Write the report.", reasoning="Ready to write.")


# Which kind of plan work each worker does (the writer is always allowed).
_WORKER_NEED = {"sql_agent": "sql", "research_agent": "research", "analyst": "analysis"}


def outside_edited_plan(state: AgentState, agent: str) -> bool:
    """True if the user edited the plan and it doesn't include this worker's kind of work."""
    need = _WORKER_NEED.get(agent)
    return (
        bool(state.get("plan_edited"))
        and need is not None
        and need not in state.get("plan_needs", [])
    )


def apply_guards(state: AgentState, decision: RouteDecision) -> RouteDecision:
    """Enforce the routing rules in code, whatever the LLM decided.

    An edited plan is binding: an agent it doesn't need is never called, even if the
    question asks for that work (the user removed it on purpose).
    """
    guarded = _routing_guards(state, decision)
    if outside_edited_plan(state, guarded.next_agent):
        alternative = fallback_route(state)  # only picks work the plan needs, else writer
        logger.warning(
            "supervisor guard: %s isn't in the edited plan -> %s",
            guarded.next_agent,
            alternative.next_agent,
        )
        return alternative
    return guarded


def _routing_guards(state: AgentState, decision: RouteDecision) -> RouteDecision:
    max_steps = get_settings().max_supervisor_steps
    if state.get("steps_taken", 0) + 1 >= max_steps:
        if decision.next_agent != "writer":
            logger.warning("supervisor guard: step limit %d reached -> writer", max_steps)
        return RouteDecision(
            next_agent="writer", task="Write the report.", reasoning="Step limit reached."
        )

    sql = current_turn(state, "sql_results")
    ok_sql = [r for r in sql if not r.get("error")]
    if decision.next_agent == "analyst" and not ok_sql:
        if len(sql) < MAX_SQL_ATTEMPTS_PER_TURN:
            logger.warning("supervisor guard: analyst before any SQL data -> sql_agent")
            return RouteDecision(
                next_agent="sql_agent",
                task=state.get("question", decision.task),
                reasoning="The analyst needs database results first.",
            )
        logger.warning("supervisor guard: analyst without SQL data, SQL keeps failing -> writer")
        return RouteDecision(
            next_agent="writer", task="Write the report.", reasoning="No data to analyze."
        )

    same_as_last = decision.next_agent == state.get("next_agent") and (
        " ".join(decision.task.lower().split())
        == " ".join(state.get("next_task", "").lower().split())
    )
    if same_as_last and decision.next_agent != "writer":
        alternative = fallback_route(state)
        if (alternative.next_agent, alternative.task) == (decision.next_agent, decision.task):
            alternative = RouteDecision(
                next_agent="writer", task="Write the report.", reasoning="Avoiding a repeat."
            )
        logger.warning(
            "supervisor guard: %s with the same task twice -> %s",
            decision.next_agent,
            alternative.next_agent,
        )
        return alternative
    return decision


async def decide(state: AgentState) -> RouteDecision:
    """LLM routing decision (falls back to deterministic routing on failure)."""
    settings = get_settings()
    if state.get("steps_taken", 0) + 1 >= settings.max_supervisor_steps:
        return fallback_route(state)  # the guard forces the writer; skip the LLM call

    system = prompts.SUPERVISOR_PROMPT.format(
        agents=prompts.AGENT_DESCRIPTIONS, history=conversation_history(state)
    )
    user = prompts.SUPERVISOR_USER.format(
        question=state.get("question", ""),
        plan="\n".join(f"{n}. {step}" for n, step in enumerate(state.get("plan", []), start=1)),
        progress=describe_progress(state),
        steps_taken=state.get("steps_taken", 0),
        max_steps=settings.max_supervisor_steps,
        plan_note=prompts.EDITED_PLAN_NOTE if state.get("plan_edited") else "",
    )
    try:
        decision = await (
            _llm()
            .with_structured_output(RouteDecision)
            .ainvoke([SystemMessage(system), HumanMessage(user)])
        )
        assert isinstance(decision, RouteDecision)
        return decision
    except Exception:
        logger.exception("supervisor: LLM failed; using deterministic routing")
        return fallback_route(state)


async def supervisor_node(state: AgentState) -> AgentState:
    decision = apply_guards(state, await decide(state))
    steps = state.get("steps_taken", 0) + 1
    logger.info(
        "supervisor: step %d -> %s: %s (%s)",
        steps,
        decision.next_agent,
        decision.task,
        decision.reasoning,
    )
    return {"next_agent": decision.next_agent, "next_task": decision.task, "steps_taken": steps}


def route_from_supervisor(state: AgentState) -> WorkerName:
    """Conditional edge: the worker chosen by the supervisor (writer if unknown)."""
    agent = state.get("next_agent", "")
    return agent if agent in WORKERS else "writer"  # type: ignore[return-value]
