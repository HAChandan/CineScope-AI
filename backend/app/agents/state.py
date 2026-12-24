"""Shared state of the main graph, its item types and its reducers.

How LangGraph combines updates (a "reducer" is the rule for merging a node's update into
the current value of a key):

- **No reducer** → the newest value replaces the old one (`question`, `plan`, `final_report`).
- **`operator.add`** → lists are joined, so results build up across agents, loop iterations
  and parallel branches (`sql_results`, `research_findings`, `charts`).
- **`add_messages`** → appends new messages, and replaces an existing message that has the
  same `id` (so a message can be updated in place).
- **`merge_sources`** → a custom reducer: appends new citations and drops duplicate URLs.

Nodes return a partial dict with only the keys they change; LangGraph applies the reducers.

Per-turn handling (decided in B8): with a checkpointer, a thread's state lives on across
questions ("turns"). The `planner` node starts every turn: it creates a new `turn_id`, makes
the plan and resets the replaced fields (insights, report, review, counters). Accumulated
results are NOT cleared: every SQLResult / Finding / ChartSpec / Source is stamped with the
`turn_id` that produced it, and agents read only the current turn's items through
`current_turn()`. The full history of the thread stays in one state, grouped by turn_id.
"""

import operator
from typing import Annotated, Any, Literal, NotRequired, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from app.db.serialization import JSONValue

AgentName = Literal["sql_agent", "research_agent", "analyst", "writer"]


class SQLResult(TypedDict):
    """One SQL Agent run: the task, the SQL that ran and its (JSON-safe) result."""

    task: str  # what the supervisor asked for
    sql: str
    columns: list[str]
    rows: list[list[JSONValue]]  # JSON-safe, at most SQL_ROW_LIMIT rows
    row_count: int
    summary: str  # one- or two-sentence natural-language summary
    error: str | None
    turn_id: NotRequired[str]  # the turn that produced it (stamped by the node wrapper)


class Source(TypedDict):
    """A web citation."""

    title: str
    url: str
    turn_id: NotRequired[str]


class Finding(TypedDict):
    """One Research Agent run: a cited summary and the sources it cites."""

    task: str
    summary: str
    sources: list[Source]
    turn_id: NotRequired[str]


class ChartSpec(TypedDict):
    """A chart ready for the frontend."""

    id: str
    title: str
    figure: dict  # Plotly figure as a dict (fig.to_plotly_json(), made JSON-safe)
    turn_id: NotRequired[str]


def merge_sources(left: list[Source] | None, right: list[Source] | None) -> list[Source]:
    """Custom reducer: append new sources, skipping URLs already seen (keeps first-seen order).

    Duplicates inside `right` are dropped too, so two research runs that cite the same page
    produce one citation. Uniqueness is per turn: the same URL cited in a later turn is kept
    for that turn, so each turn has its own complete source list.
    """

    def key(source: Source) -> tuple[str | None, str]:
        return source.get("turn_id"), source["url"]

    merged = list(left or [])
    seen = {key(source) for source in merged}
    for source in right or []:
        if key(source) not in seen:
            seen.add(key(source))
            merged.append(source)
    return merged


def current_turn(state: "AgentState", key: str) -> list[Any]:
    """Items of an accumulated list (`sql_results`, `research_findings`, `charts`, `sources`)
    that belong to the current turn. Items without a turn_id count as current."""
    turn_id = state.get("turn_id")
    items = state.get(key) or []  # type: ignore[misc]
    if turn_id is None:
        return list(items)
    return [item for item in items if item.get("turn_id", turn_id) == turn_id]


def stamp(items: list[Any], turn_id: str | None) -> list[Any]:
    """Copy items with `turn_id` set (used by node wrappers before returning results)."""
    return [item | {"turn_id": turn_id} if turn_id else item for item in items]


class AgentState(TypedDict, total=False):
    """State shared by every node of the main graph."""

    # ---- Conversation ----
    # add_messages: appends new messages; a message with an existing id replaces that message.
    messages: Annotated[list[AnyMessage], add_messages]

    # ---- Current request (no reducer: each write replaces the previous value) ----
    question: str  # replaced: the user's latest question
    turn_id: str  # replaced: new id per question, set by the planner; tags this turn's results
    plan: list[str]  # replaced: the planner's plan for this turn (whole list at once)
    plan_needs: list[str]  # replaced: which kinds of work the plan needs ("sql", "research", ...)
    next_agent: str  # replaced: routing decision read by the supervisor router
    next_task: str  # replaced: instruction for the next worker
    steps_taken: int  # replaced: supervisor writes the new count (it does the +1 itself)
    plan_approved: bool  # replaced: set by the approval gate; False after a rejected plan
    plan_edited: bool  # replaced: True when the user edited the plan at the approval gate

    # ---- Accumulated results (reducers append) ----
    # operator.add: each SQL Agent run returns [one SQLResult]; lists are concatenated.
    sql_results: Annotated[list[SQLResult], operator.add]
    # operator.add: each Research Agent run returns [one Finding].
    research_findings: Annotated[list[Finding], operator.add]
    # operator.add: the analyst returns 0-3 charts per run.
    charts: Annotated[list[ChartSpec], operator.add]
    # merge_sources: appends citations from every research run, without duplicate URLs.
    sources: Annotated[list[Source], merge_sources]

    # ---- Analysis and report (no reducer: replaced) ----
    insights: list[str]  # replaced: the analyst's latest 3-5 bullets
    final_report: str  # replaced: each writer revision overwrites the draft
    review_feedback: str  # replaced: the critic's latest feedback for the writer
    revision_count: int  # replaced: number of critic reviews so far (critic writes n + 1)
    review_approved: bool  # replaced: the critic's latest verdict (read by route_from_critic)
    review_issues: list[str]  # replaced: the critic's latest issues (sent as the `review` event)


CANCELLED_REPORT = "Request cancelled by user."
HISTORY_PAIRS = 3
HISTORY_ANSWER_CHARS = 700


def recent_history(state: "AgentState", max_pairs: int = HISTORY_PAIRS) -> str:
    """The last `max_pairs` earlier question/answer pairs of the thread, as text.

    The current question (the last human message) is excluded. Answers are cut before their
    Sources section and shortened, which keeps the key numbers and the summary.
    """
    messages = list(state.get("messages") or [])
    last_human = max((i for i, m in enumerate(messages) if m.type == "human"), default=None)
    if last_human is None:
        return ""
    pairs: list[tuple[str, str]] = []
    question: str | None = None
    for message in messages[:last_human]:
        if message.type == "human":
            question = message.text
        elif message.type == "ai" and question is not None:
            answer = message.text.split("## Sources")[0].strip()
            if answer == CANCELLED_REPORT:
                question = None
                continue
            if len(answer) > HISTORY_ANSWER_CHARS:
                answer = answer[: HISTORY_ANSWER_CHARS - 3] + "..."
            pairs.append((question, answer))
            question = None
    return "\n\n".join(f"User: {q}\nAnswer: {a}" for q, a in pairs[-max_pairs:])
