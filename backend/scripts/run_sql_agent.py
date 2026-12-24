"""Run the SQL Agent subgraph on one question and print the path, SQL, rows and summary.

Usage (from backend/):
    uv run python scripts/run_sql_agent.py "Top 10 most rented films"
    uv run python scripts/run_sql_agent.py --mermaid      # print the subgraph diagram
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from app.agents.sql_agent import sql_subgraph
from app.config import get_settings
from app.db.connection import close_pools, create_pools
from app.logging_config import setup_logging

MAX_ROWS_PRINTED = 20


def print_table(columns: list[str], rows: list[list[object]]) -> None:
    shown = [[str(v) for v in row] for row in rows[:MAX_ROWS_PRINTED]]
    widths = [min(40, max([len(c)] + [len(r[i]) for r in shown])) for i, c in enumerate(columns)]
    print("  " + " | ".join(c.ljust(w)[:w] for c, w in zip(columns, widths, strict=True)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in shown:
        print("  " + " | ".join(v.ljust(w)[:w] for v, w in zip(row, widths, strict=True)))
    if len(rows) > MAX_ROWS_PRINTED:
        print(f"  ... {len(rows) - MAX_ROWS_PRINTED} more row(s)")


async def run(question: str) -> int:
    settings = get_settings()
    await create_pools(settings)
    try:
        path: list[str] = []
        final: dict = {}
        start = time.perf_counter()
        async for update in sql_subgraph.astream({"task": question}, stream_mode="updates"):
            for node, values in update.items():
                path.append(node)
                final.update(values or {})
        elapsed = time.perf_counter() - start

        result = final["sql_results"][0]
        print(f"\nPath ({elapsed:.1f}s): {' -> '.join(path)}")
        print(f"\nSQL:\n{result['sql']}\n")
        if result["error"]:
            print(f"ERROR: {result['error']}")
        else:
            print(f"Rows: {result['row_count']}")
            print_table(result["columns"], result["rows"])
        print(f"\nSummary: {result['summary']}")
        return 1 if result["error"] else 0
    finally:
        await close_pools()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?", help="business question for the SQL Agent")
    parser.add_argument("--mermaid", action="store_true", help="print the subgraph as Mermaid")
    args = parser.parse_args()

    if args.mermaid:
        print(sql_subgraph.get_graph().draw_mermaid())
        return 0
    if not args.question:
        parser.error("give a question, or --mermaid")

    setup_logging(get_settings().log_level)
    return asyncio.run(run(args.question), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    raise SystemExit(main())
