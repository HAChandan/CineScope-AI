"""Data Analyst Agent tests.

Offline: chart building and validation from hand-made SQL results, plus the node with a
scripted LLM. Live (markers: llm, db): real SQL results analyzed by the real LLM.
"""

import json
from typing import Any

import plotly.graph_objects as go
import plotly.io as pio
import pytest

from app.agents import analyst_agent
from app.agents.analyst_agent import ChartSkipped, analyze, build_chart, build_figure
from app.agents.schemas import AnalysisOutput, ChartSpecLLM
from app.agents.state import SQLResult
from app.db.connection import Pools
from app.db.sql_tools import run_query

CATEGORY_REVENUE = SQLResult(
    task="Revenue by category",
    sql="SELECT ...",
    columns=["category", "total_revenue"],
    rows=[["Sports", 4892.19], ["Sci-Fi", 4336.01], ["Animation", 4245.31], ["Music", 3071.52]],
    row_count=4,
    summary="Sports earns the most.",
    error=None,
)
MONTHLY = SQLResult(
    task="Monthly revenue per store",
    sql="SELECT ...",
    columns=["store_id", "month", "revenue"],
    rows=[
        [1, "2007-03-01", 11826.23],
        [2, "2007-02-01", 4215.65],
        [1, "2007-02-01", 4136.19],
        [2, "2007-03-01", 12060.33],
    ],
    row_count=4,
    summary="Revenue grew from February to March.",
    error=None,
)


def spec(**overrides: Any) -> ChartSpecLLM:
    base: dict[str, Any] = {
        "should_chart": True,
        "chart_type": "bar",
        "x": "category",
        "y": "total_revenue",
        "title": "Revenue by category",
        "sql_result_index": 0,
    }
    return ChartSpecLLM.model_validate(base | overrides)


def assert_loads_in_plotly(figure: dict[str, Any]) -> go.Figure:
    text = json.dumps(figure)
    assert '"bdata"' not in text  # plain lists, no base64 typed arrays
    return pio.from_json(text)  # raises if Plotly can't load it


# ---- chart building ----


def test_bar_chart_is_valid_plotly_json() -> None:
    chart = build_chart(spec(), CATEGORY_REVENUE)
    assert chart is not None and chart["id"] and chart["title"] == "Revenue by category"
    fig = assert_loads_in_plotly(chart["figure"])
    trace = fig.data[0]
    assert trace.type == "bar"
    assert list(trace.x) == ["Sports", "Sci-Fi", "Animation", "Music"]
    assert list(trace.y) == [4892.19, 4336.01, 4245.31, 3071.52]
    assert "template" not in chart["figure"]["layout"] or not chart["figure"]["layout"]["template"]


def test_line_chart_sorted_by_date_with_series() -> None:
    chart = build_chart(
        spec(chart_type="line", x="month", y="revenue", series="store_id", title="Monthly"),
        MONTHLY,
    )
    assert chart is not None
    fig = assert_loads_in_plotly(chart["figure"])
    assert [t.type for t in fig.data] == ["scatter", "scatter"]  # px.line -> scatter traces
    assert [t.name for t in fig.data] == ["1", "2"]
    assert list(fig.data[0].x) == ["2007-02-01", "2007-03-01"]
    assert fig.data[0].mode == "lines+markers"


def test_pie_groups_small_slices() -> None:
    rows = [[f"c{i}", 100 - i] for i in range(16)]
    result = CATEGORY_REVENUE | {"rows": rows, "row_count": 16}
    chart = build_chart(spec(chart_type="pie"), result)
    assert chart is not None
    fig = assert_loads_in_plotly(chart["figure"])
    labels = list(fig.data[0].labels)
    assert len(labels) == analyst_agent.PIE_MAX_SLICES and labels[-1] == "Other"
    assert sum(fig.data[0].values) == sum(r[1] for r in rows)


def test_scatter_chart() -> None:
    result = SQLResult(
        task="Length vs rate",
        sql="",
        columns=["length", "rental_rate"],
        rows=[[86, 0.99], [48, 4.99], [120, 2.99]],
        row_count=3,
        summary="",
        error=None,
    )
    chart = build_chart(spec(chart_type="scatter", x="length", y="rental_rate"), result)
    assert chart is not None
    assert assert_loads_in_plotly(chart["figure"]).data[0].mode == "markers"


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"x": "genre"}, "x column 'genre'"),
        ({"y": "revenue"}, "y column 'revenue'"),
        ({"series": "store"}, "series column 'store'"),
        ({"y": "category"}, "not numeric"),
        ({"chart_type": "table"}, "Data tab"),
        ({"should_chart": False}, "isn't worth a chart"),
    ],
)
def test_bad_specs_are_skipped(overrides: dict[str, Any], reason: str) -> None:
    with pytest.raises(ChartSkipped, match=reason):
        build_figure(spec(**overrides), CATEGORY_REVENUE)
    assert build_chart(spec(**overrides), CATEGORY_REVENUE) is None  # no crash


def test_numeric_strings_are_accepted_for_y() -> None:
    result = CATEGORY_REVENUE | {"rows": [["Sports", "4892.19"], ["Music", "3071.52"]]}
    assert build_chart(spec(), result) is not None


# ---- analyze() with a scripted LLM ----


class ScriptedAnalyst:
    def __init__(self, output: AnalysisOutput) -> None:
        self.output = output
        self.prompts: list[str] = []

    def with_structured_output(self, schema: type) -> "ScriptedAnalyst":
        return self

    async def ainvoke(self, messages: Any) -> AnalysisOutput:
        self.prompts.append(messages[-1].content)
        return self.output


async def test_analyze_builds_valid_charts_and_skips_bad_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    llm = ScriptedAnalyst(
        AnalysisOutput(
            insights=["Sports leads with $4,892.19."],
            charts=[
                spec(),
                spec(x="genre", title="bad column"),
                spec(sql_result_index=5, title="bad index"),
                spec(),  # duplicate of the first
            ],
        )
    )
    monkeypatch.setattr(analyst_agent, "_llm", lambda: llm)

    insights, charts = await analyze("Top categories?", [CATEGORY_REVENUE])

    assert insights == ["Sports leads with $4,892.19."]
    assert [c["title"] for c in charts] == ["Revenue by category"]
    assert "SQL result 0: Revenue by category" in llm.prompts[0]


async def test_analyze_without_usable_results_skips_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_llm() -> None:
        raise AssertionError("LLM must not be called")

    monkeypatch.setattr(analyst_agent, "_llm", no_llm)
    failed = CATEGORY_REVENUE | {"error": "boom", "rows": [], "row_count": 0}
    insights, charts = await analyze("q", [failed])
    assert charts == [] and "no usable data" in insights[0]


async def test_analyst_node_survives_llm_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class Broken:
        def with_structured_output(self, schema: type) -> "Broken":
            return self

        async def ainvoke(self, messages: Any) -> None:
            raise RuntimeError("503 overloaded")

    monkeypatch.setattr(analyst_agent, "_llm", Broken)
    out = await analyst_agent.analyst_node({"question": "q", "sql_results": [CATEGORY_REVENUE]})
    assert out == {"insights": ["Sports earns the most."], "charts": []}


# ---- live: real SQL + real LLM ----

LIVE_REVENUE_SQL = """
SELECT c.name AS category, ROUND(SUM(p.amount)::numeric, 2) AS total_revenue
FROM payment p
JOIN rental r ON r.rental_id = p.rental_id
JOIN inventory i ON i.inventory_id = r.inventory_id
JOIN film_category fc ON fc.film_id = i.film_id
JOIN category c ON c.category_id = fc.category_id
GROUP BY c.name ORDER BY total_revenue DESC"""

LIVE_MONTHLY_SQL = """
SELECT DATE_TRUNC('month', payment_date)::date AS month,
       ROUND(SUM(amount)::numeric, 2) AS revenue
FROM payment GROUP BY month ORDER BY month"""


async def live_result(task: str, sql: str) -> SQLResult:
    q = await run_query(sql)
    assert q["error"] is None
    return SQLResult(task=task, sql=sql, summary="", **q)


@pytest.mark.llm
@pytest.mark.db
async def test_live_revenue_by_category_makes_bar_chart(db_pools: Pools) -> None:
    result = await live_result("Revenue by category", LIVE_REVENUE_SQL)
    insights, charts = await analyze("Revenue by category", [result])

    assert 3 <= len(insights) <= 5
    assert charts, "expected at least one chart"
    fig = assert_loads_in_plotly(charts[0]["figure"])
    assert fig.data[0].type in ("bar", "pie")
    assert any(c["figure"]["data"][0]["type"] == "bar" for c in charts)


@pytest.mark.llm
@pytest.mark.db
async def test_live_monthly_trend_makes_line_chart(db_pools: Pools) -> None:
    result = await live_result("Monthly revenue trend", LIVE_MONTHLY_SQL)
    insights, charts = await analyze("Monthly revenue trend", [result])

    assert insights
    line = [c for c in charts if c["figure"]["data"][0].get("mode", "").startswith("lines")]
    assert line, f"expected a line chart, got {[c['figure']['data'][0]['type'] for c in charts]}"
    assert_loads_in_plotly(line[0]["figure"])
