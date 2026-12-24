"""Research Agent tests.

Offline tests cover citation checking, result merging and the Tavily -> DuckDuckGo fallback.
Live tests (markers: llm, web) check the plan's acceptance criteria.
"""

import re
from typing import Any

import pytest
from pydantic import SecretStr

from app.agents import research_agent
from app.agents.research_agent import (
    SearchError,
    SearchHit,
    merge_hits,
    renumber_citations,
    research,
    web_search,
)
from app.config import get_settings


def hit(n: int, url: str | None = None) -> SearchHit:
    return SearchHit(
        title=f"Title {n}",
        url=url or f"https://site{n}.com/page",
        content=f"content {n}",
        published=None,
    )


def cited_numbers(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\[(\d+)\]", text)]


# ---- citation checking ----


def test_renumber_orders_sources_by_first_citation() -> None:
    hits = [hit(1), hit(2), hit(3)]
    text, sources = renumber_citations("Horror grew [3]. Streaming rose [1][3].", hits)
    assert text == "Horror grew [1]. Streaming rose [2][1]."
    assert [s["url"] for s in sources] == [hits[2]["url"], hits[0]["url"]]


def test_renumber_drops_made_up_numbers() -> None:
    text, sources = renumber_citations("Fact [1]. Invented [9].", [hit(1), hit(2)])
    assert text == "Fact [1]. Invented."
    assert len(sources) == 1


def test_renumber_splits_comma_lists() -> None:
    text, sources = renumber_citations("Both say so [2, 1].", [hit(1), hit(2)])
    assert text == "Both say so [1][2]."
    assert [s["title"] for s in sources] == ["Title 2", "Title 1"]


def test_renumber_leaves_years_alone() -> None:
    text, _ = renumber_citations("In [2026] horror grew [1].", [hit(1)])
    assert text == "In [2026] horror grew [1]."


def test_renumber_without_citations_keeps_all_results() -> None:
    text, sources = renumber_citations("No citations here.", [hit(1), hit(2)])
    assert text == "No citations here."
    assert len(sources) == 2


def test_every_citation_matches_a_source() -> None:
    hits = [hit(n) for n in range(1, 6)]
    text, sources = renumber_citations("A [5]. B [2][4]. C [7]. D [2].", hits)
    assert all(1 <= n <= len(sources) for n in cited_numbers(text))
    assert sorted(set(cited_numbers(text))) == list(range(1, len(sources) + 1))


# ---- merging ----


def test_merge_hits_round_robin_and_dedupe() -> None:
    a = [hit(1), hit(2, "https://shared.com/x/")]
    b = [hit(3, "https://shared.com/x#top"), hit(4)]
    merged = merge_hits([a, b])
    # rank 0: a[0], b[0]; rank 1: a[1] is the same page as b[0] (slash/#fragment) -> skipped
    assert [h["title"] for h in merged] == ["Title 1", "Title 3", "Title 4"]


def test_merge_hits_treats_amp_and_www_as_same_page() -> None:
    a = [hit(1, "https://news.com/story"), hit(2, "https://www.news.com/story/amp")]
    b = [hit(3, "https://amp.news.com/story?amp=1")]
    assert [h["title"] for h in merge_hits([a, b])] == ["Title 1"]


def test_merge_hits_respects_limit() -> None:
    assert len(merge_hits([[hit(n) for n in range(20)]], limit=10)) == 10


# ---- provider fallback ----


async def test_web_search_falls_back_when_tavily_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    async def tavily_fails(query: str) -> list[SearchHit]:
        raise SearchError("Tavily failed: Error 401: Unauthorized")

    async def ddg(query: str) -> list[SearchHit]:
        return [hit(1)]

    monkeypatch.setattr(research_agent, "search_tavily", tavily_fails)
    monkeypatch.setattr(research_agent, "search_duckduckgo", ddg)
    monkeypatch.setattr(get_settings(), "search_provider", "tavily")
    assert await web_search("q") == [hit(1)]


async def test_research_with_no_results_returns_clean_finding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def queries(task: str) -> list[str]:
        return ["q1", "q2"]

    async def nothing(query: str) -> list[SearchHit]:
        raise SearchError("all providers failed")

    monkeypatch.setattr(research_agent, "make_queries", queries)
    monkeypatch.setattr(research_agent, "web_search", nothing)
    finding = await research("obscure topic")
    assert finding["sources"] == []
    assert "unavailable" in finding["summary"]


async def test_research_agent_node_returns_findings_and_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_research(task: str) -> Any:
        return {"task": task, "summary": "x [1]", "sources": [{"title": "t", "url": "u"}]}

    monkeypatch.setattr(research_agent, "research", fake_research)
    out = await research_agent.research_agent_node({"next_task": "trends"})
    assert out["research_findings"][0]["task"] == "trends"
    assert out["sources"] == [{"title": "t", "url": "u"}]


# ---- live (real LLM + internet) ----


@pytest.mark.llm
@pytest.mark.web
async def test_horror_trends_has_real_cited_sources() -> None:
    finding = await research("Current streaming market trends for horror movies")
    sources = finding["sources"]
    numbers = cited_numbers(finding["summary"])

    assert len(sources) >= 3
    assert all(s["url"].startswith(("http://", "https://")) for s in sources)
    assert numbers, "summary has no citations"
    assert all(1 <= n <= len(sources) for n in numbers)  # every [n] matches a source
    assert 100 <= len(finding["summary"].split()) <= 320


@pytest.mark.llm
@pytest.mark.web
async def test_invalid_tavily_key_uses_fallback_or_fails_cleanly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "search_provider", "tavily")
    monkeypatch.setattr(settings, "tavily_api_key", SecretStr("tvly-invalid-key"))

    finding = await research("How are physical media rental businesses adapting to streaming?")

    assert finding["summary"]
    if finding["sources"]:  # fallback worked
        assert all(s["url"].startswith(("http://", "https://")) for s in finding["sources"])
    else:  # clean error, no crash
        assert "unavailable" in finding["summary"] or "No relevant" in finding["summary"]
