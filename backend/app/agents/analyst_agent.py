"""Data Analyst Agent: insights and interactive charts from SQL results.

The LLM never writes executable code. It returns `AnalysisOutput` (structured output):
3-5 insights and 0-3 `ChartSpecLLM` specs naming a chart type and columns. Python then:

1. loads the chosen SQLResult into a pandas DataFrame (all rows, not just those the LLM saw),
2. validates the spec: x / y / series must be real columns and y must be numeric,
3. builds the figure with plotly.express and converts it to plain JSON.

Invalid specs are skipped with a warning; they never crash the node.

Figures are plain JSON lists (Plotly 7 would otherwise emit base64 "typed arrays") with no
layout template: the frontend applies its own theme. The "table" chart type is skipped because
the frontend's Data tab already shows every result as a table.
"""

import base64
import json
import logging
import uuid
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from plotly.graph_objects import Figure

from app.agents import prompts
from app.agents.schemas import AnalysisOutput, ChartSpecLLM
from app.agents.state import AgentState, ChartSpec, SQLResult, current_turn, stamp
from app.config import get_settings
from app.db.serialization import to_json_safe
from app.llm.factory import get_llm

logger = logging.getLogger(__name__)

PIE_MAX_SLICES = 10  # beyond this, the smallest slices are grouped as "Other"


def _llm() -> BaseChatModel:
    return get_llm()


# ---------------------------------------------------------------------------------------
# Chart building (pure Python, no LLM)
# ---------------------------------------------------------------------------------------


class ChartSkipped(ValueError):
    """A chart spec can't be built from the data; the message says why."""


def _label(column: str) -> str:
    return column.replace("_", " ").strip().capitalize()


def _plain_json(value: Any) -> Any:
    """Make a Plotly figure dict plain JSON: decode typed arrays and numpy values to lists."""
    if isinstance(value, dict):
        if "bdata" in value and "dtype" in value:
            array = np.frombuffer(base64.b64decode(value["bdata"]), dtype=np.dtype(value["dtype"]))
            if value.get("shape"):
                shape = [int(n) for n in str(value["shape"]).split(",")]
                array = array.reshape(shape)
            return _plain_json(array.tolist())
        return {str(k): _plain_json(v) for k, v in value.items()}
    if isinstance(value, np.ndarray):
        return _plain_json(value.tolist())
    if isinstance(value, (list, tuple)):
        return [_plain_json(v) for v in value]
    if isinstance(value, np.generic):
        return _plain_json(value.item())
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return to_json_safe(value)


def figure_to_json(fig: Figure) -> dict[str, Any]:
    figure = _plain_json(fig.to_plotly_json())
    json.dumps(figure)  # guarantee it serializes
    return figure


def build_figure(spec: ChartSpecLLM, result: SQLResult) -> Figure:
    """Validate `spec` against `result` and build the Plotly figure, or raise ChartSkipped."""
    if not spec.should_chart:
        raise ChartSkipped("the analyst decided this data isn't worth a chart")
    if spec.chart_type == "table":
        raise ChartSkipped("'table' charts are shown in the Data tab instead")

    columns = result["columns"]
    if len(set(columns)) != len(columns):
        raise ChartSkipped(f"duplicate column names in result: {columns}")
    df = pd.DataFrame(result["rows"], columns=columns)
    if df.empty:
        raise ChartSkipped("the result has no rows")

    for role, column in (("x", spec.x), ("y", spec.y), ("series", spec.series)):
        if column is not None and column not in df.columns:
            raise ChartSkipped(f"{role} column {column!r} not in result columns {columns}")
    if spec.series is not None and spec.series in (spec.x, spec.y):
        raise ChartSkipped("series must differ from x and y")

    try:
        df[spec.y] = pd.to_numeric(df[spec.y], errors="raise")
    except (ValueError, TypeError) as exc:
        raise ChartSkipped(f"y column {spec.y!r} is not numeric") from exc
    if df[spec.y].isna().all():
        raise ChartSkipped(f"y column {spec.y!r} has no values")
    if spec.series is not None:
        df[spec.series] = df[spec.series].astype(str)  # categorical colors, not a color scale

    labels = {c: _label(c) for c in df.columns}
    common = {"title": spec.title, "labels": labels}

    match spec.chart_type:
        case "bar":
            if spec.series is None:
                df[spec.x] = df[spec.x].astype(str)  # ids like store_id are categories
            fig = px.bar(df, x=spec.x, y=spec.y, color=spec.series, barmode="group", **common)
        case "line":
            # Sort by time (then series, so legend order is stable); keep x as ISO strings.
            order = pd.to_datetime(df[spec.x], errors="coerce", format="ISO8601")
            df = df.assign(_order=order if order.notna().all() else df[spec.x])
            df = df.sort_values(["_order", *([spec.series] if spec.series else [])])
            df = df.drop(columns="_order")
            fig = px.line(df, x=spec.x, y=spec.y, color=spec.series, markers=True, **common)
        case "pie":
            if (df[spec.y] < 0).any():
                raise ChartSkipped("pie charts need non-negative values")
            df = df[[spec.x, spec.y]].copy()
            df[spec.x] = df[spec.x].astype(str)
            df = df.sort_values(spec.y, ascending=False)
            if len(df) > PIE_MAX_SLICES:
                top = df.iloc[: PIE_MAX_SLICES - 1]
                other = pd.DataFrame(
                    {spec.x: ["Other"], spec.y: [df.iloc[PIE_MAX_SLICES - 1 :][spec.y].sum()]}
                )
                df = pd.concat([top, other], ignore_index=True)
            fig = px.pie(df, names=spec.x, values=spec.y, **common)
        case "scatter":
            fig = px.scatter(df, x=spec.x, y=spec.y, color=spec.series, **common)
        case _:
            raise ChartSkipped(f"unsupported chart type {spec.chart_type!r}")

    fig.update_layout(template=None, margin={"l": 48, "r": 16, "t": 56, "b": 48})
    return fig


def build_chart(spec: ChartSpecLLM, result: SQLResult) -> ChartSpec | None:
    """Build a ChartSpec, or return None (with a warning) if the spec is unusable."""
    try:
        figure = figure_to_json(build_figure(spec, result))
    except ChartSkipped as exc:
        logger.warning("analyst: skipping chart %r: %s", spec.title, exc)
        return None
    except Exception:
        logger.exception("analyst: chart %r failed", spec.title)
        return None
    return ChartSpec(id=uuid.uuid4().hex, title=spec.title, figure=figure)


# ---------------------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------------------


def usable_results(sql_results: list[SQLResult]) -> list[SQLResult]:
    return [r for r in sql_results if not r.get("error") and r.get("row_count", 0) > 0]


def format_results(results: list[SQLResult], row_limit: int) -> str:
    blocks = []
    for i, result in enumerate(results):
        shown = result["rows"][:row_limit]
        note = f" (showing first {len(shown)})" if result["row_count"] > len(shown) else ""
        lines = [
            f"SQL result {i}: {result['task']}",
            f"Summary: {result['summary']}",
            f"Rows: {result['row_count']}{note}",
            f"Columns: {', '.join(result['columns'])}",
            *(" | ".join(str(v) for v in row) for row in shown),
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


async def analyze(question: str, sql_results: list[SQLResult]) -> tuple[list[str], list[ChartSpec]]:
    """Return (insights, charts) for the question. Never raises."""
    results = usable_results(sql_results)
    if not results:
        return (
            ["There was no usable data from the database to analyze for this question."],
            [],
        )

    user = prompts.ANALYST_USER.format(
        question=question, results=format_results(results, get_settings().llm_row_limit)
    )
    try:
        out = await (
            _llm()
            .with_structured_output(AnalysisOutput)
            .ainvoke([SystemMessage(prompts.ANALYST_PROMPT), HumanMessage(user)])
        )
        assert isinstance(out, AnalysisOutput)
    except Exception:
        logger.exception("analyst: LLM analysis failed; using the SQL summaries")
        return [r["summary"] for r in results if r["summary"]], []

    insights = out.insights or [r["summary"] for r in results if r["summary"]]
    charts: list[ChartSpec] = []
    seen: set[tuple[int, str, str, str]] = set()
    for spec in out.charts:
        key = (spec.sql_result_index, spec.chart_type, spec.x, spec.y)
        if key in seen:
            continue
        seen.add(key)
        if not 0 <= spec.sql_result_index < len(results):
            logger.warning(
                "analyst: skipping chart %r: sql_result_index %d out of range (0-%d)",
                spec.title,
                spec.sql_result_index,
                len(results) - 1,
            )
            continue
        chart = build_chart(spec, results[spec.sql_result_index])
        if chart is not None:
            charts.append(chart)
    return insights, charts


async def analyst_node(state: AgentState) -> AgentState:
    """Parent-graph node: analyze the SQL results gathered so far.

    Only the current turn's SQL results are used (see `current_turn`).
    """
    question = state.get("question", "")
    sql_results = current_turn(state, "sql_results")
    logger.info("analyst: start (%d SQL result(s) this turn)", len(sql_results))
    try:
        insights, charts = await analyze(question, sql_results)
    except Exception as exc:  # never crash the main graph
        logger.exception("analyst failed")
        insights, charts = [f"Analysis failed: {exc}"], []
    logger.info("analyst: done, %d insight(s), %d chart(s)", len(insights), len(charts))
    return {"insights": insights, "charts": stamp(charts, state.get("turn_id"))}
