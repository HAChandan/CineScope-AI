"""Research Agent: web research with real, checked citations.

Kept predictable rather than fully autonomous:
1. The LLM writes 2-3 focused search queries (structured output `SearchQueries`).
2. The searches run concurrently (`asyncio.gather`).
3. The LLM writes a 150-250 word summary using only the numbered results, citing them [n].
4. Python checks the citations: numbers that don't match a result are removed, and the
   sources are renumbered in citation order, so every [n] in the summary is
   `sources[n - 1]` of the returned Finding.

Search: Tavily (`SEARCH_PROVIDER=tavily`). If Tavily fails (bad key, quota, network) or
`SEARCH_PROVIDER=duckduckgo`, the free `ddgs` metasearch is used instead.
"""

import asyncio
import logging
import re
from datetime import date
from typing import TypedDict

from ddgs import DDGS
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_tavily import TavilySearch

from app.agents import prompts
from app.agents.schemas import SearchQueries
from app.agents.state import AgentState, Finding, Source, stamp
from app.config import get_settings
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)

RESULTS_PER_QUERY = 5
MAX_RESULTS_FOR_LLM = 10
CONTENT_MAX_CHARS = 700
# ddgs engines tried in order. Some return nothing or redirect links on some days,
# so keep going until one returns real http(s) URLs.
DDGS_BACKENDS = ("yahoo", "duckduckgo", "startpage", "mojeek", "brave")
DDGS_TIMEOUT_S = 10

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


class SearchHit(TypedDict):
    title: str
    url: str
    content: str
    published: str | None


class SearchError(RuntimeError):
    """A search provider failed (bad key, quota, network, no results)."""


def _llm() -> BaseChatModel:
    return get_llm()


# ---------------------------------------------------------------------------------------
# Search providers
# ---------------------------------------------------------------------------------------


async def search_tavily(query: str) -> list[SearchHit]:
    settings = get_settings()
    if settings.tavily_api_key is None:
        raise SearchError("TAVILY_API_KEY is not set")
    tool = TavilySearch(
        max_results=RESULTS_PER_QUERY,
        topic="general",
        include_answer=False,
        tavily_api_key=settings.tavily_api_key.get_secret_value(),
    )
    try:
        response = await tool.ainvoke({"query": query})
    except Exception as exc:
        raise SearchError(f"Tavily failed: {exc}") from exc
    # langchain-tavily returns {"error": ...} instead of raising on HTTP errors.
    if not isinstance(response, dict) or "error" in response:
        error = response.get("error") if isinstance(response, dict) else response
        raise SearchError(f"Tavily failed: {error}")
    return [
        SearchHit(
            title=str(r.get("title") or r.get("url")),
            url=str(r["url"]),
            content=str(r.get("content") or ""),
            published=r.get("published_date"),
        )
        for r in response.get("results", [])
        if str(r.get("url", "")).startswith(("http://", "https://"))
    ]


def _search_ddgs_sync(query: str) -> list[SearchHit]:
    errors = []
    for backend in DDGS_BACKENDS:
        try:
            raw = DDGS(timeout=DDGS_TIMEOUT_S).text(
                query, max_results=RESULTS_PER_QUERY, backend=backend
            )
        except Exception as exc:
            errors.append(f"{backend}: {exc}")
            continue
        hits = [
            SearchHit(
                title=str(r.get("title") or r.get("href")),
                url=str(r["href"]),
                content=str(r.get("body") or ""),
                published=r.get("date"),
            )
            for r in raw
            if str(r.get("href", "")).startswith(("http://", "https://"))
        ]
        if hits:
            return hits
        errors.append(f"{backend}: no usable results")
    raise SearchError("DuckDuckGo search failed: " + "; ".join(errors))


async def search_duckduckgo(query: str) -> list[SearchHit]:
    return await asyncio.to_thread(_search_ddgs_sync, query)


async def web_search(query: str) -> list[SearchHit]:
    """Search with the configured provider, falling back to DuckDuckGo if Tavily fails."""
    if get_settings().search_provider == "tavily":
        try:
            hits = await search_tavily(query)
            logger.info("research: tavily %r -> %d result(s)", query, len(hits))
            return hits
        except SearchError as exc:
            logger.warning("research: %s; falling back to DuckDuckGo", exc)
    hits = await search_duckduckgo(query)
    logger.info("research: duckduckgo %r -> %d result(s)", query, len(hits))
    return hits


# ---------------------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------------------


async def make_queries(task: str) -> list[str]:
    """Step 1: 2-3 search queries from the LLM (falls back to the task itself)."""
    system = prompts.RESEARCH_QUERIES_PROMPT.format(year=date.today().year)
    try:
        out = await (
            _llm()
            .with_structured_output(SearchQueries)
            .ainvoke([SystemMessage(system), HumanMessage(f"Research task: {task}")])
        )
        assert isinstance(out, SearchQueries)
        return out.queries
    except Exception:
        logger.exception("research: query generation failed; searching the task text")
        return [task[:200]]


def _normalize_url(url: str) -> str:
    """Key for spotting the same page: no #fragment, trailing slash, or AMP variant."""
    key = url.split("#", 1)[0].lower().rstrip("/")
    key = key.removesuffix("/amp").removesuffix("?amp=1").removesuffix("?amp")
    return key.replace("://amp.", "://").replace("://www.", "://").rstrip("/")


def merge_hits(
    per_query: list[list[SearchHit]], limit: int = MAX_RESULTS_FOR_LLM
) -> list[SearchHit]:
    """Round-robin across queries (so each query is represented) and drop duplicate URLs."""
    merged: list[SearchHit] = []
    seen: set[str] = set()
    for rank in range(max((len(h) for h in per_query), default=0)):
        for hits in per_query:
            if rank < len(hits) and len(merged) < limit:
                key = _normalize_url(hits[rank]["url"])
                if key not in seen:
                    seen.add(key)
                    merged.append(hits[rank])
    return merged


def format_results(hits: list[SearchHit]) -> str:
    blocks = []
    for n, hit in enumerate(hits, start=1):
        content = " ".join(hit["content"].split())
        if len(content) > CONTENT_MAX_CHARS:
            content = content[: CONTENT_MAX_CHARS - 3] + "..."
        published = f"\nPublished: {hit['published']}" if hit["published"] else ""
        blocks.append(f"[{n}] {hit['title']}\nURL: {hit['url']}{published}\n{content}")
    return "\n\n".join(blocks)


def renumber_citations(summary: str, hits: list[SearchHit]) -> tuple[str, list[Source]]:
    """Keep only valid citations, renumber them 1..k in order of first use.

    Returns the rewritten summary and the cited sources, where `[n]` is `sources[n - 1]`.
    `[1, 3]` becomes `[1][2]`. Numbers outside the result list are removed (the LLM made
    them up). If nothing valid is cited, every result is returned as a source.
    """
    new_number: dict[int, int] = {}

    def replace(match: re.Match[str]) -> str:
        numbers = [int(n) for n in re.split(r"\s*,\s*", match.group(1))]
        if all(n > len(hits) + 50 for n in numbers):
            return match.group(0)  # e.g. "[2026]": not a citation
        out = []
        for n in numbers:
            if 1 <= n <= len(hits):
                new_number.setdefault(n, len(new_number) + 1)
                out.append(f"[{new_number[n]}]")
        return "".join(out)

    text = _CITATION.sub(replace, summary)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)  # tidy spaces left by removed citations
    if not new_number:
        return text, [Source(title=h["title"], url=h["url"]) for h in hits]
    ordered = sorted(new_number, key=new_number.__getitem__)
    return text, [Source(title=hits[n - 1]["title"], url=hits[n - 1]["url"]) for n in ordered]


async def research(task: str) -> Finding:
    """Run the full research pipeline for one task. Never raises."""
    queries = await make_queries(task)
    logger.info("research: queries=%s", queries)

    outcomes = await asyncio.gather(*(web_search(q) for q in queries), return_exceptions=True)
    per_query: list[list[SearchHit]] = []
    for query, outcome in zip(queries, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            logger.warning("research: search %r failed: %s", query, outcome)
        else:
            per_query.append(outcome)
    hits = merge_hits(per_query)

    if not hits:
        failed = all(isinstance(o, BaseException) for o in outcomes)
        reason = "Web search is unavailable right now" if failed else "No relevant web results"
        return Finding(task=task, summary=f"{reason} for: {task}", sources=[])

    system = prompts.RESEARCH_PROMPT.format(today=date.today().isoformat())
    user = prompts.RESEARCH_USER.format(task=task, results=format_results(hits))
    try:
        reply = await _llm().ainvoke([SystemMessage(system), HumanMessage(user)])
        summary = reply.text.strip()
    except Exception as exc:
        logger.exception("research: summary failed")
        titles = "; ".join(h["title"] for h in hits[:5])
        return Finding(
            task=task,
            summary=f"Search results were found but couldn't be summarized ({exc}). "
            f"Top results: {titles}",
            sources=[Source(title=h["title"], url=h["url"]) for h in hits],
        )

    summary, sources = renumber_citations(summary, hits)
    return Finding(task=task, summary=summary, sources=sources)


async def research_agent_node(state: AgentState) -> AgentState:
    """Parent-graph node: research the supervisor's `next_task`."""
    task = state.get("next_task") or state.get("question", "")
    logger.info("research_agent: start task=%r", task)
    try:
        finding = await research(task)
    except Exception as exc:  # never crash the main graph
        logger.exception("research_agent failed")
        finding = Finding(task=task, summary=f"Research failed: {exc}", sources=[])
    logger.info("research_agent: done, %d source(s)", len(finding["sources"]))
    # The Finding keeps its own numbering; `sources` (merge_sources) collects all citations.
    turn_id = state.get("turn_id")
    return {
        "research_findings": stamp([finding], turn_id),
        "sources": stamp(finding["sources"], turn_id),
    }
