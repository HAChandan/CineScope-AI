"""SQL Agent subgraph tests.

- Retry-cycle tests use a scripted fake LLM against the real database (marker: db).
- The real-LLM tests (markers: llm, db) run the plan's 10 questions and a real recovery.
- The graph-shape test needs nothing external.
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.agents import sql_agent
from app.agents.schemas import GeneratedSQL
from app.agents.sql_agent import sql_subgraph
from app.agents.state import SQLResult
from app.config import get_settings
from app.db.connection import Pools

BROKEN_SQL = "SELECT nonexistent_column FROM film"
GOOD_SQL = "SELECT COUNT(*) AS film_count FROM film"


class _Structured:
    def __init__(self, parent: "ScriptedLLM") -> None:
        self.parent = parent

    async def ainvoke(self, messages: Any) -> GeneratedSQL:
        self.parent.structured_calls += 1
        return GeneratedSQL(sql=next(self.parent.sqls), reasoning="scripted")


class ScriptedLLM:
    """Returns the given SQL strings in order; plain calls return a fixed summary."""

    def __init__(self, sqls: list[str] | Iterator[str]) -> None:
        self.sqls = iter(sqls)
        self.structured_calls = 0

    def with_structured_output(self, schema: type) -> _Structured:
        return _Structured(self)

    async def ainvoke(self, messages: Any) -> AIMessage:
        return AIMessage("Scripted summary.")


async def run_subgraph(task: str) -> tuple[list[str], SQLResult]:
    """Run the subgraph, returning the node path and the single SQLResult."""
    path: list[str] = []
    results: list[SQLResult] = []
    async for update in sql_subgraph.astream({"task": task}, stream_mode="updates"):
        for node, values in update.items():
            path.append(node)
            results.extend((values or {}).get("sql_results", []))
    assert len(results) == 1
    return path, results[0]


# ---- graph shape (no external services) ----


def test_subgraph_mermaid_has_expected_shape() -> None:
    mermaid = sql_subgraph.get_graph().draw_mermaid()
    for edge in [
        "__start__ --> load_schema",
        "load_schema --> generate_sql",
        "generate_sql --> validate_sql",
        "validate_sql -.-> execute_sql",
        "validate_sql -.-> fix_sql",
        "validate_sql -.-> fail_gracefully",
        "execute_sql -.-> summarize_result",
        "execute_sql -.-> fix_sql",
        "execute_sql -.-> fail_gracefully",
        "fix_sql --> validate_sql",
        "summarize_result --> __end__",
        "fail_gracefully --> __end__",
    ]:
        assert edge in mermaid, edge


# ---- retry cycle with a scripted LLM (real database) ----


@pytest.mark.db
async def test_broken_sql_triggers_fix_and_recovers(
    db_pools: Pools, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = ScriptedLLM([BROKEN_SQL, GOOD_SQL])
    monkeypatch.setattr(sql_agent, "_llm", lambda: llm)

    path, result = await run_subgraph("How many films are there?")

    assert path == [
        "load_schema",
        "generate_sql",
        "validate_sql",
        "execute_sql",  # fails: column doesn't exist
        "fix_sql",
        "validate_sql",
        "execute_sql",
        "summarize_result",
    ]
    assert result["error"] is None
    assert result["rows"] == [[1000]]
    assert result["summary"] == "Scripted summary."


@pytest.mark.db
async def test_invalid_sql_goes_through_fix_without_touching_db(
    db_pools: Pools, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm = ScriptedLLM(["DELETE FROM film", GOOD_SQL])
    monkeypatch.setattr(sql_agent, "_llm", lambda: llm)

    path, result = await run_subgraph("How many films are there?")

    assert path[:4] == ["load_schema", "generate_sql", "validate_sql", "fix_sql"]
    assert result["error"] is None


@pytest.mark.db
async def test_gives_up_after_max_retries(db_pools: Pools, monkeypatch: pytest.MonkeyPatch) -> None:
    llm = ScriptedLLM(iter(lambda: BROKEN_SQL, None))  # endless broken SQL
    monkeypatch.setattr(sql_agent, "_llm", lambda: llm)
    max_retries = get_settings().max_sql_retries

    path, result = await run_subgraph("How many films are there?")

    assert path.count("fix_sql") == max_retries
    assert path[-1] == "fail_gracefully"
    assert llm.structured_calls == 1 + max_retries  # generate + each fix
    assert result["error"] and "nonexistent_column" in result["error"]
    assert result["rows"] == []
    assert "couldn't" in result["summary"]


@pytest.mark.db
async def test_sql_agent_node_wraps_subgraph(
    db_pools: Pools, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sql_agent, "_llm", lambda: ScriptedLLM([GOOD_SQL]))
    out = await sql_agent.sql_agent_node({"next_task": "Count films"})
    assert [r["task"] for r in out["sql_results"]] == ["Count films"]


async def test_sql_agent_node_never_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("database is down")

    monkeypatch.setattr(sql_agent.sql_subgraph, "ainvoke", boom)
    out = await sql_agent.sql_agent_node({"next_task": "Count films"})
    assert out["sql_results"][0]["error"] == "RuntimeError: database is down"


# ---- real LLM ----


class FirstBrokenThenReal:
    """The first SQL generation returns broken SQL; everything after uses the real LLM."""

    def __init__(self) -> None:
        from app.llm.factory import get_llm

        self.real = get_llm()
        self.first = True

    def with_structured_output(self, schema: type) -> Any:
        if self.first:
            self.first = False
            return _Structured(ScriptedLLM(["SELECT titel, COUNT(*) FROM films GROUP BY titel"]))
        return self.real.with_structured_output(schema)

    async def ainvoke(self, messages: Any) -> Any:
        return await self.real.ainvoke(messages)


@pytest.mark.llm
@pytest.mark.db
async def test_real_llm_fixes_broken_sql(db_pools: Pools, monkeypatch: pytest.MonkeyPatch) -> None:
    llm = FirstBrokenThenReal()
    monkeypatch.setattr(sql_agent, "_llm", lambda: llm)

    path, result = await run_subgraph("How many films are in the database?")

    assert "fix_sql" in path
    assert result["error"] is None
    assert 1000 in [v for row in result["rows"] for v in row]


def values(result: SQLResult) -> list[Any]:
    return [v for row in result["rows"] for v in row]


def has(value: Any) -> Callable[[SQLResult], bool]:
    return lambda r: value in values(r)


QUESTIONS: list[tuple[str, Callable[[SQLResult], bool]]] = [
    ("How many films are in the database?", has(1000)),
    (
        "Top 10 most rented films.",
        lambda r: r["row_count"] == 10 and "Bucket Brotherhood" in values(r) and 34 in values(r),
    ),
    ("Total revenue by store.", lambda r: r["row_count"] == 2),
    (
        "Revenue by film category, highest first.",
        lambda r: r["row_count"] == 16 and r["rows"][0][0] == "Sports",
    ),
    (
        "Number of customers per country, top 10.",
        lambda r: r["row_count"] == 10 and "India" in values(r) and 60 in values(r),
    ),
    ("Top 5 actors by revenue of the films they appear in.", lambda r: r["row_count"] == 5),
    ("Monthly revenue trend.", lambda r: r["row_count"] >= 4),
    (
        "How many inventory copies does each store have?",
        lambda r: r["row_count"] == 2 and {2270, 2311} <= set(values(r)),
    ),
    ("Average rental duration in days by category.", lambda r: r["row_count"] == 16),
    (
        "Customers with the most late returns (returned after rental_duration days).",
        lambda r: r["row_count"] > 0,
    ),
]


@pytest.mark.llm
@pytest.mark.db
@pytest.mark.parametrize(("question", "check"), QUESTIONS, ids=[q for q, _ in QUESTIONS])
async def test_sql_agent_questions(
    db_pools: Pools, question: str, check: Callable[[SQLResult], bool]
) -> None:
    _, result = await run_subgraph(question)
    assert result["error"] is None, result["error"]
    assert check(result), f"unexpected result:\nSQL: {result['sql']}\nrows: {result['rows'][:12]}"
    assert result["summary"]
