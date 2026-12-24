"""Export the main graph (with the SQL subgraph expanded) to docs/graph.mmd and docs/graph.png.

Usage (from backend/):  uv run python scripts/export_graph.py

The PNG is rendered by LangGraph's `draw_mermaid_png()`, which sends the Mermaid text (the
graph's structure only) to the mermaid.ink web service. If that fails (offline, service
down), only graph.mmd is written; it renders on GitHub and in most Markdown viewers.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `app` importable

from app.graph.builder import build_graph

DOCS = Path(__file__).resolve().parents[2] / "docs"


def main() -> int:
    drawable = build_graph().get_graph(xray=True)

    mmd = DOCS / "graph.mmd"
    mmd.write_text(drawable.draw_mermaid(), encoding="utf-8")
    print(f"Wrote {mmd}")

    png = DOCS / "graph.png"
    try:
        png.write_bytes(drawable.draw_mermaid_png())
        print(f"Wrote {png}")
    except Exception as exc:
        print(f"Skipped graph.png ({type(exc).__name__}: {exc}). graph.mmd is still available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
