"""Run the evaluation set through the full graph and write tests/eval_report.md.

Usage (from backend/):
    uv run python scripts/run_evals.py                     # all 15 questions
    uv run python scripts/run_evals.py --only sql_store_revenue combined_top_actor
    uv run python scripts/run_evals.py --category sql      # one category

For each question it records which agents ran, the time taken and which `must_contain`
facts appear in the final report (see tests/eval_questions.yaml for the rules). Questions
run one at a time to stay within the free LLM tier's rate limits.
"""

import argparse
import asyncio
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

import yaml

from app.config import get_settings
from app.db.connection import close_pools, create_pools
from app.graph.builder import build_graph, make_input, run_config
from app.llm.factory import get_llm
from app.logging_config import setup_logging
from app.tracing import configure_tracing

BACKEND = Path(__file__).resolve().parents[1]
QUESTIONS = BACKEND / "tests" / "eval_questions.yaml"
REPORT = BACKEND / "tests" / "eval_report.md"
WORKERS = ("sql_agent", "research_agent", "analyst")
FORBIDDEN = {"sql": {"research_agent"}, "research": {"sql_agent"}, "combined": set()}
PASS_TARGET = 0.8


@dataclass
class EvalResult:
    id: str
    category: str
    question: str
    agents: list[str] = field(default_factory=list)
    seconds: float = 0.0
    agents_ok: bool = False
    missing: list[str] = field(default_factory=list)
    supervisor_steps: int = 0
    error: str | None = None
    report: str = ""

    @property
    def passed(self) -> bool:
        return self.error is None and self.agents_ok and not self.missing


def normalize(text: str) -> str:
    """Lowercase and drop thousands separators: "$4,892.19" -> "$4892.19"."""
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", text).lower()


def missing_facts(report: str, must_contain: list[Any]) -> list[str]:
    text = normalize(report)
    missing = []
    for item in must_contain:
        options = item if isinstance(item, list) else [item]
        if not any(normalize(str(option)) in text for option in options):
            missing.append(" | ".join(map(str, options)))
    return missing


def check_agents(category: str, expected: list[str], ran: list[str]) -> bool:
    ran_set = set(ran)
    return set(expected) <= ran_set and not (FORBIDDEN.get(category, set()) & ran_set)


async def run_one(graph: Any, item: dict[str, Any]) -> EvalResult:
    result = EvalResult(id=item["id"], category=item["category"], question=item["question"])
    path: list[str] = []
    report = ""
    start = time.perf_counter()
    try:
        async for update in graph.astream(
            make_input(item["question"]), run_config(), stream_mode="updates"
        ):
            for node, values in update.items():
                path.append(node)
                report = (values or {}).get("final_report") or report
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
    result.seconds = time.perf_counter() - start
    result.agents = list(dict.fromkeys(n for n in path if n in WORKERS))
    result.supervisor_steps = path.count("supervisor")
    result.report = report
    result.agents_ok = check_agents(item["category"], item["expected_agents"], result.agents)
    result.missing = missing_facts(report, item.get("must_contain", []))
    if not report and result.error is None:
        result.error = "no report"
    return result


def write_report(results: list[EvalResult]) -> str:
    settings = get_settings()
    passed = sum(r.passed for r in results)
    rate = passed / len(results) if results else 0.0
    lines = [
        "# CineScope AI evaluation report",
        "",
        f"- Run: {datetime.now():%Y-%m-%d %H:%M}",
        f"- Model: {settings.llm_provider} / {settings.llm_model}",
        f"- **Pass rate: {passed}/{len(results)} = {rate:.0%}** "
        f"(target {PASS_TARGET:.0%}: {'met' if rate >= PASS_TARGET else 'NOT met'})",
        f"- Total time: {sum(r.seconds for r in results) / 60:.1f} min",
        "",
        "## By category",
        "",
        "| Category | Passed | Total | Rate |",
        "|---|---|---|---|",
    ]
    for category in ("sql", "research", "combined"):
        group = [r for r in results if r.category == category]
        if group:
            ok = sum(r.passed for r in group)
            lines.append(f"| {category} | {ok} | {len(group)} | {ok / len(group):.0%} |")
    lines += [
        "",
        "## Questions",
        "",
        "| Result | Id | Agents that ran | Agents OK | Missing facts | Steps | Time |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        missing = "; ".join(r.missing) or "-"
        if r.error:
            missing = f"ERROR: {r.error}"[:120]
        lines.append(
            f"| {'✅' if r.passed else '❌'} | {r.id} | {', '.join(r.agents) or '-'} | "
            f"{'yes' if r.agents_ok else 'no'} | {missing.replace('|', '/')} | "
            f"{r.supervisor_steps} | {r.seconds:.0f}s |"
        )
    failures = [r for r in results if not r.passed]
    if failures:
        lines += ["", "## Failed answers", ""]
        for r in failures:
            lines += [f"### {r.id}", "", f"> {r.question}", "", r.report or "(no report)", ""]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"Pass rate {passed}/{len(results)} = {rate:.0%}. Report: {REPORT}"


async def llm_available() -> bool:
    """One tiny LLM call before spending 15 runs on a model that is down or out of quota.

    The agents fall back to default plans and routing when the LLM fails, so an evaluation
    run against an exhausted quota would finish with meaningless results instead of failing.
    """
    try:
        await get_llm(settings=get_settings().model_copy(update={"llm_max_retries": 0})).ainvoke(
            "Reply with OK."
        )
        return True
    except Exception as exc:
        print(f"The LLM is not available, so the evaluation was not run:\n  {exc}"[:600])
        return False


async def main(only: list[str], category: str | None) -> int:
    items = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))["questions"]
    if only:
        items = [q for q in items if q["id"] in only]
    if category:
        items = [q for q in items if q["category"] == category]
    if not items:
        print("No questions selected.")
        return 1

    if not await llm_available():
        return 2

    await create_pools(get_settings())
    try:
        graph = build_graph()
        results = []
        for n, item in enumerate(items, start=1):
            print(f"[{n}/{len(items)}] {item['id']}: {item['question']}", flush=True)
            result = await run_one(graph, item)
            status = "PASS" if result.passed else "FAIL"
            detail = result.error or (f"missing {result.missing}" if result.missing else "")
            if not result.agents_ok:
                detail = f"agents {result.agents} (expected {item['expected_agents']}) {detail}"
            print(f"    {status} {result.seconds:.0f}s {detail}".rstrip(), flush=True)
            results.append(result)
        print(write_report(results))
        return 0
    finally:
        await close_pools()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="*", default=[], help="question ids to run")
    parser.add_argument("--category", choices=["sql", "research", "combined"])
    args = parser.parse_args()
    settings = get_settings()
    setup_logging("WARNING")
    configure_tracing(settings)
    raise SystemExit(
        asyncio.run(main(args.only, args.category), loop_factory=asyncio.SelectorEventLoop)
    )
