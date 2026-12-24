"""Tests for the structured-output models.

The validator tests need nothing external. The `llm` tests make real calls to check the
configured provider can fill these schemas (Gemini's structured output supports a subset of
JSON Schema, so it's worth checking).
"""

import pytest
from pydantic import ValidationError

from app.agents.schemas import (
    AnalysisOutput,
    ChartSpecLLM,
    CriticVerdict,
    GeneratedSQL,
    Plan,
    RouteDecision,
)


def chart(**overrides: object) -> dict[str, object]:
    base = {
        "should_chart": True,
        "chart_type": "bar",
        "x": "category",
        "y": "revenue",
        "title": "Revenue by category",
        "sql_result_index": 0,
    }
    return base | overrides


# ---- validators ----


def test_plan_trims_to_six_steps_and_drops_blanks() -> None:
    plan = Plan(
        steps=["a", " ", "b", "c", "d", "e", "f", "g"],
        needs_sql=True,
        needs_research=False,
        needs_analysis=False,
    )
    assert plan.steps == ["a", "b", "c", "d", "e", "f"]


def test_plan_needs_a_step() -> None:
    with pytest.raises(ValidationError):
        Plan(steps=[], needs_sql=True, needs_research=False, needs_analysis=False)
    with pytest.raises(ValidationError):
        Plan(steps=["  "], needs_sql=True, needs_research=False, needs_analysis=False)


def test_route_decision_rejects_unknown_agent() -> None:
    with pytest.raises(ValidationError):
        RouteDecision(next_agent="critic", task="x", reasoning="y")  # type: ignore[arg-type]


def test_chart_spec_defaults_and_bounds() -> None:
    spec = ChartSpecLLM.model_validate(chart())
    assert spec.series is None
    with pytest.raises(ValidationError):
        ChartSpecLLM.model_validate(chart(chart_type="radar"))
    with pytest.raises(ValidationError):
        ChartSpecLLM.model_validate(chart(sql_result_index=-1))


def test_analysis_output_trims_insights_and_charts() -> None:
    out = AnalysisOutput.model_validate(
        {"insights": ["1", "2", "3", "4", "5", "6"], "charts": [chart() for _ in range(5)]}
    )
    assert len(out.insights) == 5
    assert len(out.charts) == 3
    assert AnalysisOutput(insights=["x"]).charts == []


def test_critic_verdict_defaults() -> None:
    assert CriticVerdict(approved=True).issues == []
    assert CriticVerdict(approved=False, issues=["wrong total", ""]).issues == ["wrong total"]


# ---- real LLM ----


@pytest.mark.llm
@pytest.mark.parametrize(
    ("model", "prompt"),
    [
        (
            Plan,
            "Plan how to answer: 'Which film categories earn the most revenue, and are those "
            "genres trending in streaming today?' for a DVD rental company's database.",
        ),
        (
            RouteDecision,
            "Plan: 1. Query revenue by category. 2. Write report. Nothing done yet. "
            "Pick the next agent.",
        ),
        (GeneratedSQL, "Count the films in the dvdrental table `film`."),
        (
            AnalysisOutput,
            "Data (SQL result 0) columns [category, revenue]: Sports 5314.21, "
            "Sci-Fi 4756.98, Animation 4656.30. Give insights and a chart.",
        ),
        (
            CriticVerdict,
            "Question: how many films? SQL result: 1000. Report: 'There are 1200 "
            "films.' Review the report.",
        ),
    ],
)
def test_llm_fills_schema(model: type, prompt: str) -> None:
    from app.llm.factory import get_llm

    result = get_llm().with_structured_output(model).invoke(prompt)
    assert isinstance(result, model)
    if isinstance(result, CriticVerdict):
        assert result.approved is False and result.issues
    if isinstance(result, AnalysisOutput):
        assert result.insights and result.charts
        assert result.charts[0].sql_result_index == 0
