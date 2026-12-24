# CineScope AI — Backend

Multi-agent AI business analyst for the PostgreSQL `dvdrental` sample database
(LangGraph + FastAPI). Ask a business question in plain English; agents query the database,
research the web, analyze and chart the results, then write and review a cited report that
streams to the client. The full plan is in [`../docs/BACKEND_PLAN.md`](../docs/BACKEND_PLAN.md).

## Prerequisites

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)
- PostgreSQL 16+ (developed against 18)
- Git
- The `dvdrental.tar` sample backup ([postgresqltutorial.com](https://www.postgresqltutorial.com/postgresql-getting-started/postgresql-sample-database/))

On Windows, PostgreSQL's `bin` folder is usually not on `PATH`. Either add
`C:\Program Files\PostgreSQL\<version>\bin` to `PATH`, or call the tools by full path.

## 1. Restore the database

```powershell
createdb -U postgres -h localhost dvdrental
pg_restore -U postgres -h localhost -d dvdrental "path\to\dvdrental.tar"
psql -U postgres -h localhost -d dvdrental -c "SELECT COUNT(*) FROM film;"   # → 1000
```

## 2. Create the users and the app database

Edit the `change_me` passwords in `scripts/setup_db.sql` first, then:

```powershell
psql -U postgres -h localhost -f scripts/setup_db.sql
```

This creates:

| Object | Purpose |
|---|---|
| `cinescope_ro` | Read-only login used by the SQL Agent. `default_transaction_read_only = on`, `statement_timeout = 10s`, no access to `staff.password` / `staff.picture` (so `SELECT * FROM staff` fails — intended). |
| `cinescope_app` database | LangGraph checkpoints and thread metadata. |
| `cinescope_app_user` | Owner of `cinescope_app`. |

Check it:

```powershell
psql -U cinescope_ro -h localhost -d dvdrental -c "SELECT COUNT(*) FROM film"          # 1000
psql -U cinescope_ro -h localhost -d dvdrental -c "DELETE FROM film WHERE film_id=1"   # fails
psql -U cinescope_ro -h localhost -d dvdrental -c "SELECT password FROM staff"         # fails
```

## 3. Python environment

```powershell
cd backend
uv sync
copy .env.example .env   # then fill in API keys and DB passwords
uv run python -c "import langgraph, fastapi, psycopg; print('ok')"
```

## 4. Running

Start the API with `run.py` (not `uvicorn app.main:app` directly):

```powershell
uv run python run.py              # http://127.0.0.1:8000, Swagger UI at /docs
uv run python run.py --reload     # dev: restart on changes under app/
uv run python run.py --port 8080
```

**Why `run.py`:** on Windows, psycopg's async mode needs the *selector* event loop.
Uvicorn 0.58 creates its own loop through a loop factory and ignores
`asyncio.set_event_loop_policy()`; its built-in `asyncio` factory picks the Proactor loop
on Windows. `run.py` passes `loop="asyncio:SelectorEventLoop"` (a custom factory), which
Uvicorn also uses in the `--reload` worker process. Plain `uvicorn app.main:app` on Windows
fails on the first database call.

On startup the app opens the database pools, sets up the checkpoint and `threads` tables in
`cinescope_app`, warms the schema caches and builds the graph.

Try it:

```powershell
curl.exe http://127.0.0.1:8000/api/health
curl.exe -N -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" -d '{\"thread_id\":\"t1\",\"message\":\"Top 5 categories by revenue\"}'
```

The terminal client runs the graph without the server:

```powershell
uv run python scripts/run_graph_cli.py "How many films are there?"
uv run python scripts/run_graph_cli.py --thread t1 "Revenue per store?"   # saved thread
uv run python scripts/run_graph_cli.py --approve "Top categories and genre trends?"
```

## Architecture

![Main graph](../docs/graph.png)

One LangGraph `StateGraph` (`app/graph/builder.py`), regenerated with
`uv run python scripts/export_graph.py` (writes `docs/graph.mmd` and `docs/graph.png`):

| Node | Does | File |
|---|---|---|
| `planner` | Starts each question (a *turn*): new `turn_id`, a 1-6 step plan, per-turn reset | `agents/supervisor.py` |
| `approval_gate` | Optional human-in-the-loop: `interrupt()` until the plan is approved, edited or rejected | `agents/supervisor.py` |
| `supervisor` | Picks the next agent and its task (LLM), then code guards: step limit, no analyst without data, no repeats | `agents/supervisor.py` |
| `sql_agent` | Subgraph: load schema → generate SQL → validate (sqlglot guard) → execute (read-only role) → fix and retry on errors → summarize | `agents/sql_agent.py` |
| `research_agent` | Web search (Tavily, DuckDuckGo fallback) → cited summary | `agents/research_agent.py` |
| `analyst` | Insights and Plotly charts from the SQL results | `agents/analyst_agent.py` |
| `writer` | Markdown report with `[n]` citations (streams tokens) | `agents/writer_agent.py` |
| `critic` | Checks the report against the data; rejected drafts go back to the writer (max `MAX_REVISIONS`) | `agents/critic_agent.py` |

Key ideas:

- **State** (`agents/state.py`): lists that grow (`sql_results`, `research_findings`,
  `charts`, `sources`) use reducers; every item carries the `turn_id` that made it, and agents
  read only the current turn's items (`current_turn()`).
- **Memory**: the Postgres checkpointer (`memory/checkpointer.py`) saves the state after
  every step per `thread_id`, so follow-up questions see the last 3 Q&A pairs and paused
  approvals survive restarts. `memory/history.py` rebuilds a thread's turns for the API.
- **Safety**: the SQL Agent connects as `cinescope_ro` (read-only, statement timeout, no
  sensitive columns), and `db/sql_guard.py` rejects anything but one `SELECT` and adds a `LIMIT`.
- **Streaming** (`graph/streaming.py`): graph updates, writer tokens and custom
  `agent_start`/`agent_end` events become the SSE events of the API contract
  (BACKEND_PLAN Section 9).
- **LLM** (`llm/factory.py`): `get_llm()` builds the model from `LLM_PROVIDER` / `LLM_MODEL`
  (Gemini by default; Anthropic, OpenAI and Azure OpenAI also work).

## Testing

```powershell
uv run pytest -m "not llm"     # fast: no LLM calls (~20 s; needs Postgres for `db` tests)
uv run pytest                  # everything, including live LLM and web tests (~10 min)
uv run pytest -m "not db"      # without a database
```

Markers: `llm` (calls the LLM, needs an API key), `db` (needs Postgres), `web` (needs
internet search). Tests without markers run anywhere.

### Evaluation

`tests/eval_questions.yaml` holds 15 questions (6 SQL, 3 research, 6 combined) with the agents
each should use and facts its answer must contain (checked against the database).

```powershell
uv run python scripts/run_evals.py                       # all, ~15-20 min
uv run python scripts/run_evals.py --category sql
uv run python scripts/run_evals.py --only sql_store_revenue
```

**LLM quota:** Gemini's free tier allows 500 requests per day per model, and a full graph run
makes about 6-15 LLM calls. The live tests plus one evaluation use roughly 300-400, so don't
run both on the same day as heavy manual testing. When the quota is exhausted the agents fall
back to default behaviour and calls slow down with retries; `run_evals.py` checks the LLM
first and stops with the quota error instead.

It writes `tests/eval_report.md` with the pass rate per category, the agents that ran, the
missing facts and the full text of failed answers. The target is ≥ 80%.

## Debugging with LangSmith

[LangSmith](https://smith.langchain.com) shows every run as a tree: graph → node → LLM call,
with prompts, outputs, timings and errors. It has a free tier.

1. Create an API key in LangSmith (Settings → API Keys).
2. In `backend/.env`:
   ```
   LANGSMITH_TRACING=true
   LANGSMITH_API_KEY=<your key>
   LANGSMITH_PROJECT=cinescope-ai
   ```
3. Start the API or a script (`run.py`, `run_graph_cli.py`, `run_evals.py`). They call
   `app.tracing.configure_tracing()`, which copies these settings into the process
   environment where LangChain looks for them. With tracing on but no key, a warning is
   logged and tracing stays off.

What you'll see: a root run named `cinescope` with one child per node (`planner`,
`supervisor`, `sql_agent` with its own steps, ..., `critic`), and the LLM calls inside each.
API runs carry the `thread_id` in their metadata, so all turns of a conversation can be
filtered together. Useful for:

- **Wrong routing**: open the `supervisor` run to see the plan, the progress it was shown
  and its `RouteDecision`.
- **Bad SQL**: the `sql_agent` subtree shows each generated query, the guard or database
  error, and the fix attempts.
- **A rejected report**: the `critic` run shows its `analysis` and `issues`.

The data (questions, SQL results, web pages) goes to LangSmith's servers when tracing is on.

## Project layout

```
backend/
├── app/
│   ├── main.py, config.py, logging_config.py
│   ├── api/       # FastAPI routes and schemas
│   ├── db/        # pools, SQL guard, SQL tools, JSON serialization
│   ├── llm/       # get_llm() factory
│   ├── agents/    # state, prompts, supervisor, SQL/research/analyst/writer/critic agents
│   ├── graph/     # graph builder and SSE streaming
│   ├── memory/    # Postgres checkpointer, thread history
│   └── tracing.py # LangSmith switch
├── scripts/       # setup_db.sql, run_graph_cli, run_evals, export_graph, smoke_llm
├── tests/         # pytest suite, eval_questions.yaml, eval_report.md
└── run.py         # Windows-safe Uvicorn entry point
```

## Development

```powershell
uv run ruff format .
uv run ruff check .
uv run pytest
```
