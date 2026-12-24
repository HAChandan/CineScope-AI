"""Tests for the AgentState reducers (no LLM or database needed)."""

import operator
from typing import get_type_hints

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.agents.state import AgentState, Finding, Source, SQLResult, merge_sources


def sql_result(task: str) -> SQLResult:
    return SQLResult(
        task=task, sql="SELECT 1", columns=["x"], rows=[[1]], row_count=1, summary="", error=None
    )


def source(url: str, title: str = "t") -> Source:
    return Source(title=title, url=url)


# ---- operator.add ----


def test_operator_add_joins_result_lists() -> None:
    first = [sql_result("revenue by category")]
    second = [sql_result("top films")]
    merged = operator.add(first, second)
    assert [r["task"] for r in merged] == ["revenue by category", "top films"]
    assert first == [sql_result("revenue by category")]  # inputs not mutated


# ---- merge_sources ----


def test_merge_sources_appends_new_sources() -> None:
    left = [source("https://a.com")]
    right = [source("https://b.com")]
    assert [s["url"] for s in merge_sources(left, right)] == ["https://a.com", "https://b.com"]


def test_merge_sources_skips_duplicate_urls_keeping_first() -> None:
    left = [source("https://a.com", "first title")]
    right = [source("https://a.com", "second title"), source("https://b.com")]
    merged = merge_sources(left, right)
    assert [s["url"] for s in merged] == ["https://a.com", "https://b.com"]
    assert merged[0]["title"] == "first title"


def test_merge_sources_dedupes_within_new_batch() -> None:
    right = [source("https://a.com"), source("https://a.com"), source("https://b.com")]
    assert [s["url"] for s in merge_sources([], right)] == ["https://a.com", "https://b.com"]


def test_merge_sources_handles_empty_and_none() -> None:
    assert merge_sources(None, None) == []
    assert merge_sources([source("https://a.com")], []) == [source("https://a.com")]


def test_merge_sources_does_not_mutate_inputs() -> None:
    left = [source("https://a.com")]
    merge_sources(left, [source("https://b.com")])
    assert left == [source("https://a.com")]


# ---- add_messages ----


def test_add_messages_appends() -> None:
    messages = add_messages(
        [HumanMessage("Top categories?", id="1")], [AIMessage("Sports", id="2")]
    )
    assert [m.content for m in messages] == ["Top categories?", "Sports"]


def test_add_messages_replaces_message_with_same_id() -> None:
    messages = add_messages(
        [HumanMessage("q", id="1"), AIMessage("draft", id="2")],
        [AIMessage("final", id="2")],
    )
    assert [m.content for m in messages] == ["q", "final"]


def test_add_messages_assigns_ids() -> None:
    messages = add_messages([], [HumanMessage("hello")])
    assert messages[0].id


# ---- the reducers wired into AgentState ----


def test_every_accumulating_field_has_its_reducer() -> None:
    hints = get_type_hints(AgentState, include_extras=True)
    reducers = {
        name: hint.__metadata__[0] for name, hint in hints.items() if hasattr(hint, "__metadata__")
    }
    assert reducers == {
        "messages": add_messages,
        "sql_results": operator.add,
        "research_findings": operator.add,
        "charts": operator.add,
        "sources": merge_sources,
    }


def test_reducers_merge_parallel_branches_in_a_graph() -> None:
    """Two branches run in the same step; reducers merge both, plain keys are replaced."""

    def start(state: AgentState) -> AgentState:
        return {"question": "q1", "sql_results": [sql_result("seed")]}

    def sql_branch(state: AgentState) -> AgentState:
        return {"sql_results": [sql_result("revenue")], "sources": [source("https://a.com")]}

    def research_branch(state: AgentState) -> AgentState:
        finding = Finding(task="trends", summary="s", sources=[source("https://a.com")])
        return {
            "research_findings": [finding],
            "sources": [source("https://a.com"), source("https://b.com")],
        }

    def finish(state: AgentState) -> AgentState:
        return {"question": "q2", "messages": [AIMessage("done")]}

    g = StateGraph(AgentState)
    g.add_node("start", start)
    g.add_node("sql_branch", sql_branch)
    g.add_node("research_branch", research_branch)
    g.add_node("finish", finish)
    g.add_edge(START, "start")
    g.add_edge("start", "sql_branch")  # fan out: both run in the same step
    g.add_edge("start", "research_branch")
    g.add_edge(["sql_branch", "research_branch"], "finish")  # fan in
    g.add_edge("finish", END)

    out = g.compile().invoke({"messages": [HumanMessage("hi")]})

    assert out["question"] == "q2"  # no reducer: replaced
    assert [r["task"] for r in out["sql_results"]] == ["seed", "revenue"]  # operator.add
    assert len(out["research_findings"]) == 1
    assert sorted(s["url"] for s in out["sources"]) == ["https://a.com", "https://b.com"]
    assert [m.content for m in out["messages"]] == ["hi", "done"]  # add_messages
