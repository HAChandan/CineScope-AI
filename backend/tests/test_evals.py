"""Scoring helpers of scripts/run_evals.py and the shape of the eval set (Phase B11)."""

from pathlib import Path

import yaml

from scripts.run_evals import check_agents, missing_facts, normalize

QUESTIONS = Path(__file__).parent / "eval_questions.yaml"


def test_normalize_drops_thousands_separators_only() -> None:
    assert normalize("Revenue $4,892.19 and 1,000 films") == "revenue $4892.19 and 1000 films"
    assert normalize("stores 1, 2 and 3") == "stores 1, 2 and 3"


def test_missing_facts() -> None:
    report = "## Summary\nSports earned $4,892.19.\n\n## Sources\n- [1] x"
    assert missing_facts(report, ["sports", "4892.19", "## Sources"]) == []
    assert missing_facts(report, ["Animation"]) == ["Animation"]
    assert missing_facts(report, [["DVD", "Sports"]]) == []
    assert missing_facts(report, [["DVD", "disc"]]) == ["DVD | disc"]


def test_check_agents() -> None:
    assert check_agents("sql", ["sql_agent"], ["sql_agent", "analyst"])
    assert not check_agents("sql", ["sql_agent"], ["sql_agent", "research_agent"])
    assert not check_agents("research", ["research_agent"], ["sql_agent", "research_agent"])
    assert check_agents(
        "combined", ["sql_agent", "research_agent"], ["research_agent", "sql_agent"]
    )
    assert not check_agents("combined", ["sql_agent", "research_agent"], ["sql_agent"])


def test_eval_set_shape() -> None:
    questions = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    counts = {
        c: sum(q["category"] == c for q in questions) for c in ("sql", "research", "combined")
    }
    assert counts == {"sql": 6, "research": 3, "combined": 6}
    assert len({q["id"] for q in questions}) == 15
    for q in questions:
        assert q["question"] and q["expected_agents"] and q["must_contain"]
