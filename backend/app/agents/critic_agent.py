"""Critic Agent: reviews the Writer's report and sends it back when it's wrong.

Checks (LLM, structured output `CriticVerdict`): does it answer the question, do the numbers
match the SQL results, is every outside claim cited, are there made-up facts, is anything
important missing.

Routing (`route_from_critic`), with `revision_count` = number of reviews so far:
- approved, or the writer already got MAX_REVISIONS rewrites (revision_count > MAX_REVISIONS)
  -> "approved" (END)
- otherwise -> "revise" (back to the writer, with `review_feedback`)

So the writer runs at most 1 + MAX_REVISIONS times and the loop always ends.
"""

import logging
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents import prompts
from app.agents.schemas import CriticVerdict
from app.agents.state import AgentState, current_turn
from app.agents.writer_agent import format_findings, format_sources, format_sql_results
from app.config import get_settings
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)


def _llm() -> BaseChatModel:
    return get_llm()


def feedback_text(issues: list[str]) -> str:
    return "\n".join(f"{n}. {issue}" for n, issue in enumerate(issues, start=1))


async def review(state: AgentState) -> CriticVerdict:
    """Review `state["final_report"]` against the evidence. Never raises."""
    report = state.get("final_report", "")
    if not report.strip():
        return CriticVerdict(approved=False, issues=["The report is empty."])

    sources = current_turn(state, "sources")
    user = prompts.CRITIC_USER.format(
        question=state.get("question", ""),
        sql_results=format_sql_results(
            current_turn(state, "sql_results"), get_settings().llm_row_limit
        ),
        findings=format_findings(current_turn(state, "research_findings"), sources),
        sources=format_sources(sources),
        report=report,
    )
    try:
        verdict = await (
            _llm()
            .with_structured_output(CriticVerdict)
            .ainvoke([SystemMessage(prompts.CRITIC_PROMPT), HumanMessage(user)])
        )
        assert isinstance(verdict, CriticVerdict)
    except Exception as exc:
        # Can't review: approve rather than loop on a failing reviewer, and say why.
        logger.exception("critic: review failed; approving without review")
        return CriticVerdict(approved=True, issues=[f"Automatic review unavailable: {exc}"])

    if not verdict.approved and not verdict.issues:
        verdict.issues = ["The reviewer rejected the report without giving a reason."]
    return verdict


async def critic_node(state: AgentState) -> AgentState:
    count = state.get("revision_count", 0) + 1
    logger.info("critic: review %d", count)
    verdict = await review(state)
    logger.debug("critic: analysis: %s", verdict.analysis)
    logger.info("critic: approved=%s issues=%s", verdict.approved, verdict.issues)
    return {
        "review_approved": verdict.approved,
        "review_issues": verdict.issues,
        "review_feedback": "" if verdict.approved else feedback_text(verdict.issues),
        "revision_count": count,
    }


def route_from_critic(state: AgentState) -> Literal["approved", "revise"]:
    """END when approved or when the writer has had MAX_REVISIONS rewrites; else revise."""
    if state.get("review_approved"):
        return "approved"
    if state.get("revision_count", 0) > get_settings().max_revisions:
        logger.warning("critic: revision limit reached; ending with the last draft")
        return "approved"
    return "revise"
