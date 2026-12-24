"""Writer and Critic tests.

Offline: citation handling, routing, and the writer <-> critic loop with scripted LLMs.
Live (marker: llm): report structure, critic approval, catching a wrong number and fixing it,
and token streaming through LangGraph.
"""

import re
from typing import Any

import pytest
from langchain_core.messages import AIMessage, AIMessageChunk
from langgraph.graph import END, START, StateGraph

from app.agents import critic_agent, writer_agent
from app.agents.critic_agent import critic_node, route_from_critic
from app.agents.schemas import CriticVerdict
from app.agents.state import AgentState, Finding, Source, SQLResult
from app.agents.writer_agent import finalize_report, globalize_citations, writer_node
from app.config import get_settings

SOURCES = [
    Source(title="Horror tops US genre rankings", url="https://news.example/horror"),
    Source(title="Sports streaming boom", url="https://sports.example/boom"),
    Source(title="Sci-fi audiences grow", url="https://scifi.example/grow"),
]
CATEGORY_RESULT = SQLResult(
    task="Revenue by film category, highest first",
    sql="SELECT ...",
    columns=["category", "total_revenue"],
    rows=[
        ["Sports", 4892.19],
        ["Sci-Fi", 4336.01],
        ["Animation", 4245.31],
        ["Drama", 4118.46],
        ["Music", 3071.52],
    ],
    row_count=5,
    summary="Sports earned the most ($4,892.19), Music the least ($3,071.52).",
    error=None,
)
FINDING = Finding(
    task="Are top genres trending in streaming?",
    # Local numbering: [1] = sports, [2] = sci-fi (the finding's own source list)
    summary=(
        "Live sports are a major driver of new streaming subscriptions in 2026 [1]. "
        "Sci-fi series keep growing their audiences on major platforms [2]."
    ),
    sources=[SOURCES[1], SOURCES[2]],
)


def evidence(**overrides: Any) -> AgentState:
    state: AgentState = {
        "question": "Which film categories earn the most revenue, and are they trending?",
        "sql_results": [CATEGORY_RESULT],
        "research_findings": [FINDING],
        "sources": SOURCES,
        "insights": ["Sports leads; the gap to Music is $1,820.67."],
    }
    return state | overrides  # type: ignore[return-value]


# ---- citations ----


def test_globalize_citations_maps_to_shared_numbering() -> None:
    text = globalize_citations(FINDING, SOURCES)
    assert "subscriptions in 2026 [2]" in text  # local [1] = sports = global [2]
    assert "major platforms [3]" in text


def test_finalize_report_builds_sources_from_real_urls() -> None:
    llm_text = (
        "## Summary\nSports leads [2]. Made-up claim [9]. In [2026] too.\n\n"
        "## Sources\n[2] Fake title - https://fake.example"
    )
    report = finalize_report(llm_text, SOURCES)
    assert "Made-up claim." in report  # invalid [9] removed
    assert "In [2026] too." in report  # years untouched
    assert "fake.example" not in report  # LLM's own Sources section dropped
    assert report.endswith("## Sources\n- [2] Sports streaming boom — https://sports.example/boom")


def test_finalize_report_without_citations_has_no_sources_section() -> None:
    assert "## Sources" not in finalize_report("## Summary\nNo outside facts.", SOURCES)


# ---- routing ----


@pytest.mark.parametrize(
    ("state", "route"),
    [
        ({"review_approved": True, "revision_count": 1}, "approved"),
        ({"review_approved": False, "revision_count": 1}, "revise"),
        ({"review_approved": False, "revision_count": 2}, "revise"),
        ({"review_approved": False, "revision_count": 3}, "approved"),  # MAX_REVISIONS=2 used
        ({"review_approved": True, "revision_count": 9}, "approved"),
    ],
)
def test_route_from_critic(state: AgentState, route: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_revisions", 2)
    assert route_from_critic(state) == route


# ---- the loop with scripted LLMs ----


class ScriptedWriter:
    def __init__(self) -> None:
        self.calls = 0

    async def ainvoke(self, messages: Any) -> AIMessage:
        self.calls += 1
        return AIMessage(f"## Summary\nDraft {self.calls}: Sports leads [2].")


class ScriptedCritic:
    def __init__(self, verdicts: list[CriticVerdict]) -> None:
        self.verdicts = iter(verdicts)

    def with_structured_output(self, schema: type) -> "ScriptedCritic":
        return self

    async def ainvoke(self, messages: Any) -> CriticVerdict:
        return next(self.verdicts)


def review_loop() -> Any:
    g = StateGraph(AgentState)
    g.add_node("writer", writer_node)
    g.add_node("critic", critic_node)
    g.add_edge(START, "writer")
    g.add_edge("writer", "critic")
    g.add_conditional_edges("critic", route_from_critic, {"approved": END, "revise": "writer"})
    return g.compile()


async def test_loop_ends_after_max_revisions(monkeypatch: pytest.MonkeyPatch) -> None:
    writer = ScriptedWriter()
    reject = CriticVerdict(approved=False, issues=["Still wrong."])
    monkeypatch.setattr(writer_agent, "_llm", lambda: writer)
    critic = ScriptedCritic([reject] * 10)
    monkeypatch.setattr(critic_agent, "_llm", lambda: critic)
    monkeypatch.setattr(get_settings(), "max_revisions", 2)

    out = await review_loop().ainvoke(evidence())

    assert writer.calls == 3  # first draft + 2 revisions
    assert out["revision_count"] == 3
    assert out["review_approved"] is False
    assert out["final_report"].startswith("## Summary\nDraft 3")


async def test_loop_stops_when_approved(monkeypatch: pytest.MonkeyPatch) -> None:
    writer = ScriptedWriter()
    verdicts = [
        CriticVerdict(approved=False, issues=["Wrong total."]),
        CriticVerdict(approved=True),
    ]
    critic = ScriptedCritic(verdicts)
    monkeypatch.setattr(writer_agent, "_llm", lambda: writer)
    monkeypatch.setattr(critic_agent, "_llm", lambda: critic)

    out = await review_loop().ainvoke(evidence())

    assert writer.calls == 2
    assert out["review_approved"] is True and out["review_feedback"] == ""


async def test_revision_prompt_includes_draft_and_feedback() -> None:
    state = evidence(final_report="## Summary\nOld draft.", review_feedback="1. Fix the total.")
    user = writer_agent.build_writer_messages(state)[1].content
    assert "Old draft." in user and "1. Fix the total." in user


async def test_writer_and_critic_survive_llm_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken:
        def with_structured_output(self, schema: type) -> "Broken":
            return self

        async def ainvoke(self, messages: Any) -> None:
            raise RuntimeError("503 overloaded")

    monkeypatch.setattr(writer_agent, "_llm", Broken)
    monkeypatch.setattr(critic_agent, "_llm", Broken)

    written = await writer_node(evidence())
    assert "Sports earned the most" in written["final_report"]
    assert "## Sources" in written["final_report"]  # fallback still cites research
    reviewed = await critic_node(evidence(**written))
    assert reviewed["review_approved"] is True
    assert "unavailable" in reviewed["review_issues"][0]


# ---- live ----


def section_titles(report: str) -> list[str]:
    return re.findall(r"^## (.+)$", report, flags=re.MULTILINE)


@pytest.mark.llm
async def test_live_report_structure_and_approval() -> None:
    state = evidence()
    report = (await writer_node(state))["final_report"]

    titles = section_titles(report)
    assert titles[0] == "Summary"
    assert {"Key numbers", "Market context", "Sources"} <= set(titles)
    assert "4,892.19" in report or "4892.19" in report
    citations = [int(n) for n in re.findall(r"\[(\d+)\]", report.split("## Sources")[0])]
    assert citations and all(1 <= n <= len(SOURCES) for n in citations)

    review = await critic_node(state | {"final_report": report})
    assert review["review_approved"], review["review_issues"]


@pytest.mark.llm
async def test_live_critic_catches_wrong_number_and_writer_fixes_it() -> None:
    wrong = (
        "## Summary\nSports is the top category with $5,900.00 in revenue, ahead of Sci-Fi "
        "($4,336.01).\n\n## Key numbers\n- Sports: $5,900.00\n- Sci-Fi: $4,336.01\n"
        "- Music: $3,071.52\n\n## Market context\nLive sports drive new subscriptions [2].\n\n"
        "## Recommendation\n- Stock more sports titles."
    )
    state = evidence(final_report=wrong)

    review = await critic_node(state)
    assert review["review_approved"] is False
    assert any(
        "5,900" in i or "5900" in i or "4,892" in i or "4892" in i for i in review["review_issues"]
    )

    revised = (await writer_node(state | review))["final_report"]
    assert "5,900" not in revised and "5900" not in revised
    assert "4,892.19" in revised or "4892.19" in revised

    second = await critic_node(state | review | {"final_report": revised})
    assert second["review_approved"], second["review_issues"]


@pytest.mark.llm
async def test_live_writer_tokens_stream_through_langgraph() -> None:
    g = StateGraph(AgentState)
    g.add_node("writer", writer_node)
    g.add_edge(START, "writer")
    g.add_edge("writer", END)

    chunks = []
    async for message, metadata in g.compile().astream(evidence(), stream_mode="messages"):
        if metadata.get("langgraph_node") == "writer" and isinstance(message, AIMessageChunk):
            chunks.append(message.text)
    assert len(chunks) > 1, "expected the report to arrive as several token chunks"
    assert "Summary" in "".join(chunks)
