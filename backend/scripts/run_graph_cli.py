"""Run the full multi-agent graph on one question and print each node update and the report.

Usage (from backend/):
    uv run python scripts/run_graph_cli.py "Which film categories earn the most revenue?"
    uv run python scripts/run_graph_cli.py -q "How many films are there?"   # path + report only

Memory and approval (both save the conversation in Postgres):
    uv run python scripts/run_graph_cli.py --thread t1 "Revenue per store?"
    uv run python scripts/run_graph_cli.py --thread t1 "Now only for store 2"   # follow-up
    uv run python scripts/run_graph_cli.py --approve "Top 5 categories by revenue?"
"""

import argparse
import asyncio
import sys
import time
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from langgraph.types import Command

from app.config import get_settings
from app.db.connection import close_pools, create_pools
from app.graph.builder import build_graph, make_input, resume_config, run_config
from app.logging_config import setup_logging
from app.memory.checkpointer import create_checkpointer, upsert_thread
from app.tracing import configure_tracing


def short(value: Any, limit: int = 110) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


def describe(node: str, update: dict[str, Any]) -> list[str]:
    """Human-readable lines for one node's state update."""
    lines = []
    if node == "planner":
        lines.append(f"needs: {update.get('plan_needs')}")
        lines += [f"{n}. {step}" for n, step in enumerate(update.get("plan", []), start=1)]
    elif node == "supervisor":
        lines.append(
            f"step {update['steps_taken']} -> {update['next_agent']}: {short(update['next_task'])}"
        )
    elif node == "sql_agent":
        for r in update.get("sql_results", []):
            status = f"ERROR {short(r['error'])}" if r["error"] else f"{r['row_count']} row(s)"
            lines += [f"SQL: {short(r['sql'], 140)}", f"{status}. {short(r['summary'], 200)}"]
    elif node == "research_agent":
        for f in update.get("research_findings", []):
            lines.append(f"{len(f['sources'])} source(s). {short(f['summary'], 200)}")
    elif node == "analyst":
        lines += [f"insight: {short(i)}" for i in update.get("insights", [])]
        lines += [f"chart: {c['title']}" for c in update.get("charts", [])]
    elif node == "writer":
        lines.append(f"report: {len(update.get('final_report', ''))} chars")
    elif node == "approval_gate":
        if update.get("plan_edited"):
            lines += [f"edited: {n}. {s}" for n, s in enumerate(update["plan"], start=1)]
        lines.append("approved" if update.get("plan_approved") else "cancelled")
    elif node == "critic":
        lines.append(
            f"approved={update.get('review_approved')} issues={update.get('review_issues')}"
        )
    return lines


def ask_decision(plan: list[str]) -> dict[str, Any]:
    """Show the plan and read approve / edit / reject from the terminal (or piped stdin)."""
    print("\nThe plan is waiting for approval:")
    for n, step in enumerate(plan, start=1):
        print(f"    {n}. {step}")
    answer = input("[a]pprove, [e]dit or [r]eject? ").strip().lower()[:1]
    if answer == "a":
        return {"decision": "approve"}
    if answer == "e":
        print("Enter the new steps, one per line; finish with an empty line:")
        steps = []
        while line := input("> ").strip():
            steps.append(line)
        return {"decision": "edit", "plan": steps}
    return {"decision": "reject"}


async def stream(
    graph: Any, graph_input: Any, config: dict[str, Any], quiet: bool, path: list[str]
) -> str:
    """Run until the end or an interrupt, printing each node's update.

    Appends the visited nodes to `path` and returns the last report written ("" if none).
    """
    report = ""
    start = time.perf_counter()
    async for update in graph.astream(graph_input, config, stream_mode="updates"):
        for node, values in update.items():
            if node == "__interrupt__":
                continue
            values = values or {}
            path.append(node)
            report = values.get("final_report") or report
            if not quiet:
                print(f"\n[{time.perf_counter() - start:5.1f}s] {node}")
                for line in describe(node, values):
                    print(f"    {line}")
    return report


async def run(question: str, thread_id: str | None, approve: bool, quiet: bool) -> int:
    pools = await create_pools(get_settings())
    try:
        checkpointer = None
        if thread_id or approve:
            thread_id = thread_id or uuid.uuid4().hex
            checkpointer = await create_checkpointer(pools.app)
            await upsert_thread(pools.app, thread_id, question)
            print(f"Thread: {thread_id}")
        graph = build_graph(checkpointer)
        config = run_config(thread_id, require_approval=approve)

        if checkpointer is not None:
            pending = (await graph.aget_state(config)).interrupts
            if pending:
                print("This thread is waiting for a plan approval; answer it first.")
                try:
                    graph_input: Any = Command(resume=ask_decision(pending[0].value["plan"]))
                    config = resume_config(thread_id)
                except EOFError:
                    print("\nNo answer: the thread stays paused.")
                    return 0
            else:
                graph_input = make_input(question)
        else:
            graph_input = make_input(question)

        start = time.perf_counter()
        path: list[str] = []
        report = await stream(graph, graph_input, config, quiet, path)
        while checkpointer is not None:
            interrupts = (await graph.aget_state(config)).interrupts
            if not interrupts:
                break
            try:
                decision = ask_decision(interrupts[0].value["plan"])
            except EOFError:
                print(f"\nNo answer: the thread stays paused. Resume with --thread {thread_id}")
                return 0
            resume = Command(resume=decision)
            report = await stream(graph, resume, resume_config(thread_id), quiet, path) or report

        elapsed = time.perf_counter() - start
        print(f"\nPath ({elapsed:.1f}s): {' -> '.join(path)}")
        print("\n" + "=" * 80 + "\n" + (report or "(no report)") + "\n" + "=" * 80)
        return 0
    finally:
        await close_pools()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", help="business question")
    parser.add_argument("-q", "--quiet", action="store_true", help="only print the path and report")
    parser.add_argument(
        "--thread", help="thread id: saves the conversation in Postgres so follow-ups work"
    )
    parser.add_argument(
        "--approve", action="store_true", help="pause for plan approval (uses a thread)"
    )
    args = parser.parse_args()
    setup_logging("WARNING" if args.quiet else get_settings().log_level)
    configure_tracing(get_settings())
    return asyncio.run(
        run(args.question, args.thread, args.approve, args.quiet),
        loop_factory=asyncio.SelectorEventLoop,
    )


if __name__ == "__main__":
    raise SystemExit(main())
