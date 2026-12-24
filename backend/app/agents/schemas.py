"""Pydantic models for structured LLM output (`llm.with_structured_output(Model)`).

Every decision an agent makes (plan, routing, SQL, chart spec, critic verdict) is one of these
models, never free text parsed with regex. Field descriptions are sent to the LLM as part of
the schema, so they double as instructions.

Size limits (e.g. "1-6 steps") are stated in descriptions and enforced leniently by
validators that trim extras, instead of hard constraints that would fail the whole call
when the model returns one item too many.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_PLAN_STEPS = 6
MAX_INSIGHTS = 5
MAX_CHARTS = 3


def _clean_strings(items: list[str]) -> list[str]:
    """Strip whitespace and drop empty strings."""
    return [item.strip() for item in items if item and item.strip()]


class Plan(BaseModel):
    """The supervisor's plan for answering the user's question."""

    steps: list[str] = Field(
        description=f"1-{MAX_PLAN_STEPS} short, concrete steps, in order.",
        min_length=1,
    )
    needs_sql: bool = Field(description="True if the internal dvdrental database is needed.")
    needs_research: bool = Field(
        description="True if web research (news, market trends, competitors) is needed."
    )
    needs_analysis: bool = Field(
        description="True if the SQL results should be analyzed and charted."
    )

    @field_validator("steps")
    @classmethod
    def _limit_steps(cls, steps: list[str]) -> list[str]:
        cleaned = _clean_strings(steps)[:MAX_PLAN_STEPS]
        if not cleaned:
            raise ValueError("plan needs at least one non-empty step")
        return cleaned


class RouteDecision(BaseModel):
    """Which worker the supervisor calls next, and what it should do."""

    next_agent: Literal["sql_agent", "research_agent", "analyst", "writer"] = Field(
        description="The agent to run next. Choose 'writer' once enough information is gathered."
    )
    task: str = Field(description="A specific, self-contained instruction for that agent.")
    reasoning: str = Field(description="One sentence on why this agent and task are next.")


class GeneratedSQL(BaseModel):
    """A single read-only PostgreSQL query."""

    sql: str = Field(description="Exactly one read-only PostgreSQL SELECT statement.")
    reasoning: str = Field(description="One or two sentences on the tables and joins used.")


class ChartSpecLLM(BaseModel):
    """A chart the analyst wants. Python validates the columns and builds the figure."""

    should_chart: bool = Field(description="False if this data isn't worth a chart.")
    chart_type: Literal["bar", "line", "pie", "scatter", "table"]
    x: str = Field(description="Column name for the x axis (or pie labels).")
    y: str = Field(description="Numeric column name for the y axis (or pie values).")
    series: str | None = Field(
        default=None, description="Optional column to group or color by. Null if not needed."
    )
    title: str = Field(description="Short chart title.")
    sql_result_index: int = Field(
        ge=0, description="0-based index of the SQL result to plot, in the order given."
    )


class AnalysisOutput(BaseModel):
    """The data analyst's insights and chart requests."""

    insights: list[str] = Field(
        description=f"3-{MAX_INSIGHTS} short insight bullets with exact numbers from the data."
    )
    charts: list[ChartSpecLLM] = Field(
        default_factory=list, description=f"0-{MAX_CHARTS} charts that help answer the question."
    )

    @field_validator("insights")
    @classmethod
    def _limit_insights(cls, insights: list[str]) -> list[str]:
        return _clean_strings(insights)[:MAX_INSIGHTS]

    @field_validator("charts")
    @classmethod
    def _limit_charts(cls, charts: list[ChartSpecLLM]) -> list[ChartSpecLLM]:
        return charts[:MAX_CHARTS]


class CriticVerdict(BaseModel):
    """The critic's review of a report draft.

    `analysis` comes first so the model checks numbers before deciding; that keeps
    reasoning out of `issues`, which go to the writer and the UI.
    """

    analysis: str = Field(
        default="",
        description=(
            "Brief working notes: compare each number in the report with the database "
            "results, recompute stated differences/totals, and check each citation. "
            "Not shown to the user."
        ),
    )
    approved: bool = Field(description="True if the report can be shown to the user as is.")
    issues: list[str] = Field(
        default_factory=list,
        description=(
            "Only confirmed problems, each a short instruction: quote the wrong text and "
            "give the correct value. No working notes here. Empty when approved."
        ),
    )

    @field_validator("issues")
    @classmethod
    def _clean_issues(cls, issues: list[str]) -> list[str]:
        return _clean_strings(issues)


MAX_SEARCH_QUERIES = 3


class SearchQueries(BaseModel):
    """Web search queries the Research Agent will run."""

    queries: list[str] = Field(
        description=f"2-{MAX_SEARCH_QUERIES} short, focused web search queries.",
        min_length=1,
    )

    @field_validator("queries")
    @classmethod
    def _limit_queries(cls, queries: list[str]) -> list[str]:
        unique = list(dict.fromkeys(_clean_strings(queries)))[:MAX_SEARCH_QUERIES]
        if not unique:
            raise ValueError("at least one non-empty query is needed")
        return unique
