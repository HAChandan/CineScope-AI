"""End-to-end runs of the main graph with the real LLM, database and web search.

Markers: llm, db, web. These check the B8 acceptance paths and take ~1 minute each.
"""

from typing import Any

import pytest

from app.config import get_settings
from app.db.connection import Pools
from app.graph.builder import build_graph, make_input, run_config

pytestmark = [pytest.mark.llm, pytest.mark.db, pytest.mark.web]


async def run(question: str) -> tuple[list[str], dict[str, Any]]:
    graph = build_graph()
    path: list[str] = []
    final: dict[str, Any] = {}
    async for chunk in graph.astream(
        make_input(question), run_config(), stream_mode=["updates", "values"]
    ):
        mode, payload = chunk
        if mode == "updates":
            path.extend(payload)
        else:
            final = payload
    return path, final


def check_common(path: list[str], final: dict[str, Any]) -> None:
    assert path[0] == "planner"
    assert path.count("supervisor") <= get_settings().max_supervisor_steps
    assert path[-1] == "critic"
    assert final["final_report"].startswith("## Summary")


async def test_count_question_uses_sql_only(db_pools: Pools) -> None:
    path, final = await run("How many films are in the database?")
    check_common(path, final)
    workers = [n for n in path if n in ("sql_agent", "research_agent", "analyst")]
    assert workers == ["sql_agent"], path
    assert "1,000" in final["final_report"] or "1000" in final["final_report"]


async def test_market_question_uses_research_not_sql(db_pools: Pools) -> None:
    path, final = await run("What are current trends in the streaming industry?")
    check_common(path, final)
    assert "research_agent" in path and "sql_agent" not in path, path
    assert final["sources"] and "## Sources" in final["final_report"]


async def test_combined_question_uses_every_agent(db_pools: Pools) -> None:
    path, final = await run(
        "Which film categories earn the most revenue, and are those genres trending?"
    )
    check_common(path, final)
    for node in ("sql_agent", "research_agent", "analyst", "writer"):
        assert node in path, path
    assert final["charts"], "expected the analyst to make at least one chart"
    assert "## Sources" in final["final_report"]
