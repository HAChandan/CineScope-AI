"""Writer Agent: turns the gathered evidence into a cited Markdown report.

Citation numbering: the report cites the shared `state["sources"]` list, so `[n]` is
`sources[n - 1]`. That's the list the frontend links citations to. Each research Finding
numbers its own sources, so its citations are rewritten to the shared numbering before the
LLM sees them (`globalize_citations`).

After the LLM writes, Python:
- removes citations that don't exist in the source list,
- removes any "Sources" section the LLM wrote, and appends one built from the real
  source list (only the sources actually cited, with their real URLs).

The LLM runs with `streaming=True`, so LangGraph's "messages" stream mode can forward its
tokens to the UI (Phase B10).

The evidence formatting helpers here are shared with the Critic.
"""

import logging
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.agents import prompts
from app.agents.state import AgentState, Finding, Source, SQLResult, current_turn
from app.config import get_settings
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_SOURCES_HEADING = re.compile(r"^#{1,6}\s*(sources|references)\b.*$", re.IGNORECASE | re.MULTILINE)


def _llm() -> BaseChatModel:
    return get_llm(streaming=True)


# ---------------------------------------------------------------------------------------
# Evidence formatting (shared with the Critic)
# ---------------------------------------------------------------------------------------


def format_sql_results(results: list[SQLResult], row_limit: int) -> str:
    if not results:
        return "(no database results)"
    blocks = []
    for i, r in enumerate(results, start=1):
        if r.get("error"):
            blocks.append(f"Result {i}: {r['task']}\nFAILED: {r['error']}")
            continue
        shown = r["rows"][:row_limit]
        note = f" (first {len(shown)} shown)" if r["row_count"] > len(shown) else ""
        lines = [
            f"Result {i}: {r['task']}",
            f"Summary: {r['summary']}",
            f"Rows: {r['row_count']}{note}",
            f"Columns: {', '.join(r['columns'])}",
            *(" | ".join(str(v) for v in row) for row in shown),
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def format_sources(sources: list[Source]) -> str:
    if not sources:
        return "(no sources)"
    return "\n".join(f"[{n}] {s['title']} - {s['url']}" for n, s in enumerate(sources, start=1))


def globalize_citations(finding: Finding, sources: list[Source]) -> str:
    """Rewrite a finding's own [n] (n-th of finding.sources) to the shared source numbering."""
    global_number = {s["url"]: n for n, s in enumerate(sources, start=1)}

    def replace(match: re.Match[str]) -> str:
        out = []
        for local in (int(n) for n in re.split(r"\s*,\s*", match.group(1))):
            if 1 <= local <= len(finding["sources"]):
                n = global_number.get(finding["sources"][local - 1]["url"])
                if n is not None:
                    out.append(f"[{n}]")
        return "".join(out) if out else match.group(0)

    return _CITATION.sub(replace, finding["summary"])


def format_findings(findings: list[Finding], sources: list[Source]) -> str:
    if not findings:
        return "(no web research)"
    return "\n\n".join(
        f"Finding {i}: {f['task']}\n{globalize_citations(f, sources)}"
        for i, f in enumerate(findings, start=1)
    )


def format_insights(insights: list[str]) -> str:
    return "\n".join(f"- {i}" for i in insights) if insights else "(no analyst insights)"


def cited_numbers(report: str) -> list[int]:
    numbers: list[int] = []
    for match in _CITATION.finditer(report):
        numbers.extend(int(n) for n in re.split(r"\s*,\s*", match.group(1)))
    return numbers


# ---------------------------------------------------------------------------------------
# Report post-processing
# ---------------------------------------------------------------------------------------


def finalize_report(text: str, sources: list[Source]) -> str:
    """Drop invalid citations and any LLM-written Sources section; append the real one."""
    heading = _SOURCES_HEADING.search(text)
    if heading:
        text = text[: heading.start()]

    def replace(match: re.Match[str]) -> str:
        numbers = [int(n) for n in re.split(r"\s*,\s*", match.group(1))]
        if all(n > len(sources) + 50 for n in numbers):
            return match.group(0)  # e.g. "[2026]": not a citation
        return "".join(f"[{n}]" for n in numbers if 1 <= n <= len(sources))

    text = _CITATION.sub(replace, text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text).strip()

    cited = sorted({n for n in cited_numbers(text) if 1 <= n <= len(sources)})
    if cited:
        lines = [f"[{n}] {sources[n - 1]['title']} — {sources[n - 1]['url']}" for n in cited]
        text += "\n\n## Sources\n" + "\n".join(f"- {line}" for line in lines)
    return text


def fallback_report(state: AgentState) -> str:
    """A plain report from the evidence, used when the LLM call fails."""
    parts = ["## Summary", "The report writer was unavailable, so this is the raw evidence."]
    summaries = [r["summary"] for r in current_turn(state, "sql_results") if r.get("summary")]
    if summaries:
        parts += ["## Key numbers", *(f"- {s}" for s in summaries)]
    if state.get("insights"):
        parts += ["## Insights", *(f"- {i}" for i in state["insights"])]
    findings = current_turn(state, "research_findings")
    if findings:
        sources = current_turn(state, "sources")
        parts += ["## Market context", *(globalize_citations(f, sources) for f in findings)]
    return finalize_report("\n\n".join(parts), current_turn(state, "sources"))


# ---------------------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------------------


def build_writer_messages(state: AgentState) -> list[SystemMessage | HumanMessage]:
    sources = current_turn(state, "sources")
    user = prompts.WRITER_USER.format(
        question=state.get("question", ""),
        sql_results=format_sql_results(
            current_turn(state, "sql_results"), get_settings().llm_row_limit
        ),
        insights=format_insights(state.get("insights", [])),
        findings=format_findings(current_turn(state, "research_findings"), sources),
        sources=format_sources(sources),
    )
    feedback = state.get("review_feedback")
    draft = state.get("final_report")
    if feedback and draft:
        user += prompts.WRITER_REVISION.format(draft=draft, feedback=feedback)
    return [SystemMessage(prompts.WRITER_PROMPT), HumanMessage(user)]


async def writer_node(state: AgentState) -> AgentState:
    """Write (or revise) the report into `final_report`."""
    revision = bool(state.get("review_feedback") and state.get("final_report"))
    logger.info("writer: start (%s)", "revision" if revision else "first draft")
    try:
        reply = await _llm().ainvoke(build_writer_messages(state))
        report = finalize_report(reply.text, current_turn(state, "sources"))
        if not report:
            raise ValueError("empty report")
    except Exception:
        logger.exception("writer failed; using a fallback report")
        report = fallback_report(state)
    logger.info("writer: done (%d chars)", len(report))
    # Same message id for every draft of a turn: add_messages replaces the earlier draft,
    # so the conversation keeps exactly one answer per question.
    message = AIMessage(report, id=f"report-{state.get('turn_id') or 'single'}")
    return {"final_report": report, "messages": [message]}
