"""SQL Agent: a compiled LangGraph subgraph that turns a task into SQL, runs it and self-corrects.

    START -> load_schema -> generate_sql -> validate_sql
    validate_sql --ok--> execute_sql
    validate_sql --error, retries < MAX--> fix_sql -> validate_sql            (cycle)
    validate_sql --error, retries >= MAX--> fail_gracefully -> END
    execute_sql  --ok--> summarize_result -> END
    execute_sql  --error, retries < MAX--> fix_sql                            (cycle)
    execute_sql  --error, retries >= MAX--> fail_gracefully -> END

The subgraph has its own state (`SQLAgentState`). It returns one item in `sql_results`, which
the parent graph's `operator.add` reducer appends.

Mapping to the parent graph: `sql_agent_node(state: AgentState)` is a thin wrapper that calls
`sql_subgraph.ainvoke({"task": state["next_task"]})` and returns `{"sql_results": [...]}`.
A wrapper is simpler than shared keys because the two states differ (`task` vs `next_task`,
plus private keys like `retries`), and it lets the wrapper turn any crash into an error result.
"""

import logging
import operator
import time
from typing import Annotated, Literal, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents import prompts
from app.agents.schemas import GeneratedSQL
from app.agents.state import AgentState, SQLResult, recent_history, stamp
from app.config import get_settings
from app.db import sql_tools
from app.db.sql_guard import validate_sql as guard_sql
from app.db.sql_tools import QueryResult
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)

# Base tables whose full details (types + sample rows) go into the prompt. Views are only
# listed in the summary. All 15 tables fit comfortably in the context window, which avoids
# an extra LLM call to pick tables (and saves free-tier rate limit).
_DETAIL_TABLES = [
    "actor",
    "address",
    "category",
    "city",
    "country",
    "customer",
    "film",
    "film_actor",
    "film_category",
    "inventory",
    "language",
    "payment",
    "rental",
    "staff",
    "store",
]

_schema_context_cache: str | None = None


class SQLAgentState(TypedDict, total=False):
    task: str  # what the supervisor asked for (input)
    history: str  # earlier Q&A of the thread, for follow-up questions (input, may be empty)
    schema_context: str  # schema, join paths and date note for the prompts
    sql: str  # current SQL (after validate_sql: the guarded SQL that will run)
    error: str | None  # last validation or database error; None when OK
    retries: int  # number of fix_sql attempts so far
    result: QueryResult | None  # rows from execute_sql
    # Shared with the parent graph: operator.add appends this run's single SQLResult.
    sql_results: Annotated[list[SQLResult], operator.add]


def _llm() -> BaseChatModel:
    return get_llm()


def _truncate(text: str, limit: int = 600) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


# ---------------------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------------------


async def build_schema_context() -> str:
    """Schema summary + table details + join paths + date note (cached; the schema is static)."""
    global _schema_context_cache
    if _schema_context_cache is None:
        date_range = await sql_tools.get_data_date_range()
        _schema_context_cache = prompts.SQL_SCHEMA_CONTEXT.format(
            schema_summary=await sql_tools.get_schema_summary(),
            table_details=await sql_tools.get_table_schema(_DETAIL_TABLES),
            join_paths=prompts.SQL_JOIN_PATHS,
            date_note=prompts.SQL_DATE_NOTE.format(**date_range),
        )
    return _schema_context_cache


async def load_schema(state: SQLAgentState) -> SQLAgentState:
    logger.info("sql_agent.load_schema: task=%r", state.get("task"))
    return {"schema_context": await build_schema_context(), "retries": 0, "error": None}


async def generate_sql(state: SQLAgentState) -> SQLAgentState:
    logger.info("sql_agent.generate_sql")
    system = prompts.SQL_GENERATOR_PROMPT.format(
        schema_context=state["schema_context"],
        rules=prompts.SQL_RULES,
        few_shot=prompts.SQL_FEW_SHOT,
    )
    if state.get("history"):
        system += "\n" + prompts.CONVERSATION_HISTORY.format(history=state["history"])
    try:
        out = await (
            _llm()
            .with_structured_output(GeneratedSQL)
            .ainvoke([SystemMessage(system), HumanMessage(f"Task: {state['task']}")])
        )
        assert isinstance(out, GeneratedSQL)
        logger.info("sql_agent.generate_sql: %s", " ".join(out.sql.split()))
        return {"sql": out.sql, "error": None}
    except Exception as exc:  # LLM/network failure: let validate -> fix handle it
        logger.exception("sql_agent.generate_sql failed")
        return {"sql": "", "error": f"SQL generation failed: {type(exc).__name__}: {exc}"}


async def validate_sql(state: SQLAgentState) -> SQLAgentState:
    result = guard_sql(state.get("sql", ""), get_settings().sql_row_limit)
    if result.ok:
        logger.info("sql_agent.validate_sql: ok")
        return {"sql": result.sql, "error": None}
    logger.info("sql_agent.validate_sql: rejected: %s", result.error)
    return {"error": result.error}


async def execute_sql(state: SQLAgentState) -> SQLAgentState:
    result = await sql_tools.run_query(state["sql"])
    if result["error"]:
        logger.info("sql_agent.execute_sql: error: %s", result["error"])
        return {"error": result["error"], "result": None}
    logger.info("sql_agent.execute_sql: %d row(s)", result["row_count"])
    return {"result": result, "error": None}


async def fix_sql(state: SQLAgentState) -> SQLAgentState:
    retries = state.get("retries", 0) + 1
    logger.info("sql_agent.fix_sql: attempt %d, error=%s", retries, state.get("error"))
    system = prompts.SQL_FIXER_PROMPT.format(
        schema_context=state["schema_context"], rules=prompts.SQL_RULES
    )
    user = prompts.SQL_FIXER_USER.format(
        task=state["task"], sql=state.get("sql") or "(none)", error=state.get("error")
    )
    try:
        out = await (
            _llm()
            .with_structured_output(GeneratedSQL)
            .ainvoke([SystemMessage(system), HumanMessage(user)])
        )
        assert isinstance(out, GeneratedSQL)
        logger.info("sql_agent.fix_sql: %s", " ".join(out.sql.split()))
        return {"sql": out.sql, "error": None, "retries": retries}
    except Exception as exc:
        logger.exception("sql_agent.fix_sql failed")
        # Keep the old SQL; the error stays so the retry counter still moves toward the limit.
        return {"retries": retries, "error": f"SQL fix failed: {type(exc).__name__}: {exc}"}


async def summarize_result(state: SQLAgentState) -> SQLAgentState:
    settings = get_settings()
    result = state["result"]
    assert result is not None
    shown = result["rows"][: settings.llm_row_limit]

    notes = []
    if result["row_count"] > len(shown):
        notes.append(f"only the first {len(shown)} rows are shown below")
    if result["row_count"] >= settings.sql_row_limit:
        notes.append(f"the query was capped at {settings.sql_row_limit} rows; more may exist")
    user = prompts.SQL_SUMMARY_USER.format(
        task=state["task"],
        sql=state["sql"],
        row_count=result["row_count"],
        truncation_note=f" ({'; '.join(notes)})" if notes else "",
        columns=", ".join(result["columns"]),
        rows="\n".join(" | ".join(str(v) for v in row) for row in shown) or "(no rows)",
    )
    try:
        reply = await _llm().ainvoke(
            [SystemMessage(prompts.SQL_SUMMARY_PROMPT), HumanMessage(user)]
        )
        summary = reply.text.strip()
    except Exception:
        logger.exception("sql_agent.summarize_result: LLM failed, using a plain summary")
        summary = f"The query returned {result['row_count']} row(s)."

    logger.info("sql_agent.summarize_result: %s", _truncate(summary, 200))
    sql_result = SQLResult(
        task=state["task"],
        sql=state["sql"],
        columns=result["columns"],
        rows=result["rows"],
        row_count=result["row_count"],
        summary=summary,
        error=None,
    )
    return {"sql_results": [sql_result]}


async def fail_gracefully(state: SQLAgentState) -> SQLAgentState:
    error = state.get("error") or "Unknown error"
    logger.warning("sql_agent.fail_gracefully after %d fix(es): %s", state.get("retries", 0), error)
    sql_result = SQLResult(
        task=state.get("task", ""),
        sql=state.get("sql", ""),
        columns=[],
        rows=[],
        row_count=0,
        summary=(
            "I couldn't get this data from the database after "
            f"{state.get('retries', 0)} correction attempt(s). Last error: {_truncate(error, 300)}"
        ),
        error=error,
    )
    return {"sql_results": [sql_result]}


# ---------------------------------------------------------------------------------------
# Routers (conditional edges)
# ---------------------------------------------------------------------------------------


def _retry_or_fail(state: SQLAgentState) -> Literal["fix_sql", "fail_gracefully"]:
    return (
        "fix_sql" if state.get("retries", 0) < get_settings().max_sql_retries else "fail_gracefully"
    )


def route_after_validate(
    state: SQLAgentState,
) -> Literal["execute_sql", "fix_sql", "fail_gracefully"]:
    return "execute_sql" if not state.get("error") else _retry_or_fail(state)


def route_after_execute(
    state: SQLAgentState,
) -> Literal["summarize_result", "fix_sql", "fail_gracefully"]:
    return "summarize_result" if not state.get("error") else _retry_or_fail(state)


# ---------------------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------------------


def build_sql_subgraph() -> CompiledStateGraph:
    g = StateGraph(SQLAgentState)
    g.add_node("load_schema", load_schema)
    g.add_node("generate_sql", generate_sql)
    g.add_node("validate_sql", validate_sql)
    g.add_node("execute_sql", execute_sql)
    g.add_node("fix_sql", fix_sql)
    g.add_node("summarize_result", summarize_result)
    g.add_node("fail_gracefully", fail_gracefully)

    g.add_edge(START, "load_schema")
    g.add_edge("load_schema", "generate_sql")
    g.add_edge("generate_sql", "validate_sql")
    g.add_conditional_edges(
        "validate_sql",
        route_after_validate,
        {"execute_sql": "execute_sql", "fix_sql": "fix_sql", "fail_gracefully": "fail_gracefully"},
    )
    g.add_conditional_edges(
        "execute_sql",
        route_after_execute,
        {
            "summarize_result": "summarize_result",
            "fix_sql": "fix_sql",
            "fail_gracefully": "fail_gracefully",
        },
    )
    g.add_edge("fix_sql", "validate_sql")
    g.add_edge("summarize_result", END)
    g.add_edge("fail_gracefully", END)
    return g.compile(name="sql_agent")


sql_subgraph = build_sql_subgraph()


async def sql_agent_node(state: AgentState) -> AgentState:
    """Parent-graph node: run the SQL subgraph on the supervisor's `next_task`."""
    task = state.get("next_task") or state.get("question", "")
    start = time.perf_counter()
    try:
        out = await sql_subgraph.ainvoke({"task": task, "history": recent_history(state)})
        results = out.get("sql_results", [])
    except Exception as exc:  # never crash the main graph
        logger.exception("sql_agent_node failed")
        results = [
            SQLResult(
                task=task,
                sql="",
                columns=[],
                rows=[],
                row_count=0,
                summary="The SQL Agent hit an unexpected error.",
                error=f"{type(exc).__name__}: {exc}",
            )
        ]
    logger.info("sql_agent_node finished in %.1fs", time.perf_counter() - start)
    return {"sql_results": stamp(results, state.get("turn_id"))}
