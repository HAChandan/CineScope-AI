"""Windows-safe Uvicorn entry point:  uv run python run.py  [--reload] [--port 8000]

psycopg's async mode can't use Windows' default Proactor event loop. Uvicorn 0.58 ignores
`asyncio.set_event_loop_policy()` (it creates the loop itself with a loop factory, and its
"asyncio" factory picks Proactor on Windows), so we pass a custom factory instead:
`loop="asyncio:SelectorEventLoop"`. Uvicorn also uses it in the --reload worker process.
"""

import argparse
import asyncio
import sys

import uvicorn

LOOP = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the CineScope AI API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="restart on code changes (dev)")
    args = parser.parse_args()
    if sys.platform == "win32":  # for anything that still creates a loop the old way
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        reload_dirs=["app"] if args.reload else None,
        loop=LOOP,
    )


if __name__ == "__main__":
    main()
