# 🎬 CineScope AI

**A multi-agent AI business analyst for a DVD rental business.** Ask a question in plain
English, such as *"Which film categories earn the most revenue, and are those genres trending
in streaming today?"*, and a team of AI agents works on it while you watch:

- a **planner** breaks the question into steps (which you can approve, edit or reject);
- a **SQL agent** writes and runs safe, read-only queries on the PostgreSQL `dvdrental` database;
- a **research agent** searches the web for market context;
- an **analyst** turns the numbers into insights and Plotly charts;
- a **writer** drafts a cited Markdown report, and a **critic** checks it against the data
  before you see it.

Everything streams live to a React web app: the plan, each agent's progress, the SQL and its
results, the charts, the sources and the report as it is written. Conversations are saved, so
follow-up questions ("now only for store 2") build on earlier answers.

---

## Contents

1. [Features](#features)
2. [How it works](#how-it-works)
3. [Tech stack](#tech-stack)
4. [Repository layout](#repository-layout)
5. [Getting started](#getting-started)
6. [Configuration](#configuration)
7. [Using the app](#using-the-app)
8. [API](#api)
9. [Testing and quality](#testing-and-quality)
10. [Security](#security)
11. [Troubleshooting](#troubleshooting)
12. [Project status](#project-status)
13. [Further documentation](#further-documentation)

---

## Features

| Area | What you get |
|---|---|
| **Questions** | Database questions, web research questions, or both combined in one answer |
| **Live progress** | The plan, an agent timeline with durations, and the report streaming token by token |
| **Results panel** | Report (with clickable `[n]` citations), Data (SQL plus tables, CSV export), Charts (interactive Plotly) and Sources |
| **Human in the loop** | Optional plan approval: approve, edit (reorder, rewrite, delete or add steps) or reject. An edited plan is binding: the agents you removed don't run |
| **Memory** | Saved conversations in a sidebar. Follow-ups see the last 3 question-and-answer pairs, and a waiting plan survives reloads and server restarts |
| **Quality control** | A critic reviews each report against the data and sends it back for revision when needed |
| **Convenience** | Suggested questions, follow-up chips, *Ask again*, Retry, Stop, a database schema explorer, and the shortcuts Ctrl+K and Ctrl+Shift+O |
| **Design** | Light, dark and system themes; a responsive layout down to phone width; accessible (Lighthouse accessibility score 100) |

## How it works

```
                 ┌──────────────────────────── React frontend ────────────────────────────┐
                 │  Sidebar (threads) │ Chat (plan, agent timeline, answer) │ Results tabs │
                 └───────────────▲────────────────────────────────────────────┬──────────┘
                       SSE events │                                  POST /api/chat
                                  │                                  POST /api/chat/resume
                 ┌────────────────┴────────────── FastAPI ──────────────────────▼──────────┐
                 │                         LangGraph StateGraph                             │
                 │                                                                          │
                 │   planner ─► approval_gate ─► supervisor ─┬─► sql_agent ─┐               │
                 │               (interrupt)        ▲        ├─► research ──┤               │
                 │                                  │        ├─► analyst ───┤               │
                 │                                  └────────┴──────────────┘               │
                 │                                           │                              │
                 │                                           ▼                              │
                 │                                 writer ─► critic ─► done                 │
                 │                                   ▲          │ (revise)                  │
                 │                                   └──────────┘                           │
                 └──────────┬───────────────────────────────┬──────────────────────┬───────┘
                            │ read-only role                 │ checkpoints, threads │ web search
                    ┌───────▼────────┐              ┌────────▼────────┐      ┌──────▼──────┐
                    │  dvdrental DB  │              │ cinescope_app DB│      │ Tavily / DDG│
                    └────────────────┘              └─────────────────┘      └─────────────┘
```

1. **Planner.** It starts a new *turn*, writes a 1–6 step plan, and decides which kinds of work
   the question needs: SQL, research and/or analysis.
2. **Approval gate** (when enabled). The graph pauses with LangGraph's `interrupt()`. The
   frontend shows the plan in a dialog, and the decision resumes the same turn through
   `/api/chat/resume`.
3. **Supervisor.** It picks the next agent and its task with the LLM, then code guards enforce
   the rules: a step limit, no analyst before there is data, no repeated tasks, and nothing
   outside an edited plan.
4. **Workers.**
   - The **SQL agent** is a subgraph that loads the schema, generates SQL, validates it with a
     `sqlglot` guard, runs it as a read-only user, fixes and retries on errors, and
     summarizes the result.
   - The **research agent** searches the web (Tavily, with a DuckDuckGo fallback) and writes a
     cited summary.
   - The **analyst** produces insights and Plotly chart specs.
5. **Writer and critic.** The writer streams a Markdown report. The critic approves it or asks
   for a revision, up to `MAX_REVISIONS` times.
6. **Streaming.** Graph updates, LLM tokens and custom agent events are turned into one
   ordered SSE stream:
   `run_start → plan → [interrupt] → agent_start/agent_end, sql, research, chart, insights, token, review → final → done`.
7. **Memory.** A Postgres checkpointer saves the state after every step, per `thread_id`. The
   frontend keeps saved history (TanStack Query) separate from the live run (a Zustand store
   fed by a pure event reducer).

A rendered diagram of the real graph is in [`docs/graph.png`](docs/graph.png). To regenerate
it, run `uv run python scripts/export_graph.py` in `backend/`.

## Tech stack

| Layer | Technologies |
|---|---|
| **Agents** | LangGraph 1.x, LangChain 1.x, structured outputs with Pydantic |
| **LLM** | Google Gemini by default (`gemini-3.5-flash-lite`, free tier). Anthropic, OpenAI and Azure OpenAI are switchable through `LLM_PROVIDER` |
| **Backend** | Python 3.12+, FastAPI, `sse-starlette`, Uvicorn, `uv` for packages |
| **Data** | PostgreSQL 16+ (developed on 18), `psycopg` 3 with async pools, `sqlglot` for SQL validation, pandas, Plotly |
| **Search** | Tavily, with a DuckDuckGo (`ddgs`) fallback |
| **Observability** | Structured logging, optional LangSmith tracing |
| **Frontend** | Vite 8, React 19, TypeScript (strict), Tailwind CSS v4, shadcn/ui (Radix) |
| **Frontend state** | TanStack Query (server data), Zustand (UI preferences and the live run), React Router |
| **Rendering** | `react-markdown` + GFM, `react-plotly.js` (lazy-loaded), Prism SQL highlighting |
| **Tooling** | pytest, ruff, Vitest, Testing Library, oxlint, Prettier |

## Repository layout

```
Cinescope-AI/
├── README.md                ← you are here
├── docs/
│   ├── BACKEND_PLAN.md      # backend design, API contract, phases B0–B12, decisions log
│   ├── FRONTEND_PLAN.md     # frontend design, phases F1–F8, decisions log
│   ├── graph.mmd, graph.png # the LangGraph diagram
├── backend/                 # FastAPI + LangGraph service (own README and .gitignore)
│   ├── app/
│   │   ├── main.py, config.py, logging_config.py, tracing.py
│   │   ├── api/             # routes (chat, threads, meta) and request/response schemas
│   │   ├── agents/          # state, prompts, supervisor, SQL/research/analyst/writer/critic
│   │   ├── graph/           # graph builder and SSE streaming
│   │   ├── db/              # connection pools, SQL guard, SQL tools, serialization
│   │   ├── llm/             # get_llm() provider factory
│   │   └── memory/          # Postgres checkpointer, thread store, history rebuild
│   ├── scripts/             # setup_db.sql, CLI runner, evaluations, graph export
│   ├── tests/               # pytest suite, eval questions and the latest eval report
│   ├── run.py               # Windows-safe Uvicorn entry point
│   └── .env.example
└── frontend/                # React app (own README and .gitignore)
    ├── src/
    │   ├── api/             # fetch client, Query hooks, SSE stream
    │   ├── store/           # uiStore, runStore, runReducer
    │   ├── hooks/           # useChatStream, usePlanApproval, useAutoScroll, useShortcuts, …
    │   ├── components/      # layout, chat, agents, approval, results, common, ui
    │   ├── lib/             # pure helpers (formatting, citations, CSV, plan, …)
    │   ├── pages/           # ChatPage
    │   └── test/            # Vitest tests
    └── .env.example
```

## Getting started

### Prerequisites

- **PostgreSQL 16+**, with the [`dvdrental` sample database](https://www.postgresqltutorial.com/postgresql-getting-started/postgresql-sample-database/) (`dvdrental.tar`)
- **Python 3.12+** and [**uv**](https://docs.astral.sh/uv/)
- **Node.js 20+** and npm
- An **LLM API key**. A free [Google AI Studio](https://aistudio.google.com/) Gemini key is enough.
- Optional: a [Tavily](https://tavily.com/) key for better web search (DuckDuckGo is used
  without it), and a [LangSmith](https://smith.langchain.com/) key for tracing.

> **Windows:** PostgreSQL's `bin` folder is often not on `PATH`, so add it or call `psql` by
> full path. If PowerShell says *"running scripts is disabled"* for npm, use `npm.cmd`, or run
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

### 1. Database

```powershell
createdb -U postgres -h localhost dvdrental
pg_restore -U postgres -h localhost -d dvdrental "path\to\dvdrental.tar"
```

Edit the `change_me` passwords in `backend/scripts/setup_db.sql`, then create the read-only
user and the app database:

```powershell
psql -U postgres -h localhost -f backend/scripts/setup_db.sql
```

This creates:
- **`cinescope_ro`:** read-only, with a statement timeout and no access to staff passwords.
  The SQL agent uses it.
- **`cinescope_app`:** the database for checkpoints and threads, owned by `cinescope_app_user`.

### 2. Backend

```powershell
cd backend
uv sync
copy .env.example .env        # then fill in your API key(s) and the database URLs
uv run python run.py          # http://127.0.0.1:8000  (Swagger UI at /docs)
```

> Start it with `run.py`, not plain `uvicorn`. On Windows, psycopg's async mode needs the
> selector event loop, and `run.py` sets it up. Add `--reload` while developing.

Check it: `curl.exe http://127.0.0.1:8000/api/health`

### 3. Frontend

In a second terminal:

```powershell
cd frontend
npm.cmd install
copy .env.example .env        # only needed if the API isn't at http://localhost:8000
npm.cmd run dev               # http://localhost:5173
```

Open <http://localhost:5173> and pick a suggested question.

### Without the frontend

```powershell
cd backend
uv run python scripts/run_graph_cli.py "How many films are there?"
uv run python scripts/run_graph_cli.py --approve "Top categories and genre trends?"
```

## Configuration

**Backend:** `backend/.env`. The full list with comments is in `backend/.env.example`.

| Variable | Purpose |
|---|---|
| `LLM_PROVIDER`, `LLM_MODEL` | Which model to use (`google_genai` by default; also `anthropic`, `openai`, `azure_openai`) |
| `LLM_TEMPERATURE`, `LLM_MAX_RETRIES`, `LLM_TIMEOUT_S` | LLM call behaviour |
| `GOOGLE_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `AZURE_OPENAI_*` | The key for the chosen provider |
| `TAVILY_API_KEY`, `SEARCH_PROVIDER` | Web search |
| `DVD_DB_URL` | `dvdrental`, connected as the read-only `cinescope_ro` user |
| `APP_DB_URL` | `cinescope_app`, for checkpoints and threads |
| `MAX_SQL_RETRIES`, `MAX_SUPERVISOR_STEPS`, `MAX_REVISIONS` | Agent loop limits |
| `SQL_ROW_LIMIT`, `LLM_ROW_LIMIT`, `SQL_TIMEOUT_MS` | Query result and time limits |
| `REQUIRE_PLAN_APPROVAL_DEFAULT` | Default for plan approval when a request doesn't say |
| `CORS_ORIGINS`, `LOG_LEVEL` | API settings |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | Optional tracing |

**Frontend:** `frontend/.env`

| Variable | Default | Purpose |
|---|---|---|
| `VITE_API_URL` | `http://localhost:8000` | Where the backend runs |

## Using the app

| To… | Do this |
|---|---|
| Ask a question | Type in the input (Enter sends, Shift+Enter adds a new line, 2000 characters at most) or pick a suggestion |
| Watch the agents | Follow the plan card and the agent timeline. **Stop** cancels the run |
| Read the results | Use the Report / Data / Charts / Sources tabs on the right (on a phone: the **Results** switch) |
| See an older answer | Click it, or its **View report** button |
| Review plans first | Turn on **Plan approval** in the sidebar, then approve, edit or reject in the dialog. Closing the dialog keeps the plan waiting behind a **Review** banner |
| Follow up | Click a follow-up chip, or use **Ask again** / copy on any question |
| See what data exists | Open the database icon in the header (schema explorer) |
| Export | Download the report as `.md`, or a table as CSV |
| Keyboard | **Ctrl+K** (⌘K) focuses the input, **Ctrl+Shift+O** (⌘⇧O) starts a new chat |

**Example questions**
- *How many films are in each category?* (SQL)
- *What is the total revenue per store?* (SQL)
- *What are the current trends in the streaming industry?* (research)
- *Which film categories earn the most revenue, and are those genres trending in streaming today?* (combined)
- Follow-ups: *Break down by store*, *Show monthly trend*

## API

All routes are under `/api`. Interactive docs are at `http://127.0.0.1:8000/docs`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Status (`ok` / `degraded`), whether the database is reachable, and the LLM provider |
| `GET` | `/schema` | Tables and columns of `dvdrental` |
| `GET` | `/suggested-questions` | Example questions |
| `POST` | `/threads` | Create a conversation |
| `GET` | `/threads` | List conversations |
| `GET` | `/threads/{id}` | A conversation's turns and any pending plan approval |
| `DELETE` | `/threads/{id}` | Delete a conversation |
| `POST` | `/chat` | Ask a question; streams **SSE** events |
| `POST` | `/chat/resume` | Answer a plan approval (`approve` / `edit` with a plan / `reject`); streams SSE |

`/chat` and `/chat/resume` return **409** while a thread is running or is waiting for approval.
The full contract, including every event's payload, is in Section 9 of
[`docs/BACKEND_PLAN.md`](docs/BACKEND_PLAN.md).

## Testing and quality

**Backend** (`backend/`):

```powershell
uv run pytest -m "not llm"     # fast: no LLM calls (Postgres needed for `db` tests)
uv run pytest                  # everything, including live LLM and web tests
uv run ruff check .
uv run python scripts/run_evals.py   # 15 evaluation questions, writes tests/eval_report.md
```

- 213 offline tests.
- The latest evaluation passed **15 of 15** questions (SQL 6/6, research 3/3, combined 6/6),
  against a target of 80%.

**Frontend** (`frontend/`):

```powershell
npm.cmd test -- --run   # 59 Vitest tests
npm.cmd run lint        # oxlint
npm.cmd run build       # type-check + production build
```

Lighthouse accessibility scores 100 in light and dark mode.

> **LLM quota:** the free Gemini tier allows about 500 requests per day per model, and one
> question uses roughly 6–15 of them. When the quota runs out, runs slow down or look stuck.
> Wait for the reset or switch `LLM_MODEL` / `LLM_PROVIDER`.

## Security

- **Read-only data access.** The SQL agent connects as `cinescope_ro`. That user is read-only
  at the database level, has a statement timeout, and is denied sensitive columns.
- **SQL guard.** `db/sql_guard.py` accepts exactly one `SELECT` statement, rejects anything
  else, and adds a `LIMIT`.
- **Secrets.** Secrets live only in `backend/.env` and `frontend/.env`. Both are git-ignored,
  and only the `.env.example` placeholders are committed.
- **Tracing.** When LangSmith tracing is on, questions, SQL results and web content are sent to
  LangSmith.

## Troubleshooting

| Problem | Fix |
|---|---|
| The backend fails on the first database call (Windows) | Start it with `uv run python run.py`, not `uvicorn` |
| `npm` fails with "running scripts is disabled" | Use `npm.cmd`, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Vite says another dev server is already running | Only one Vite instance can run per project: stop the other one |
| Runs hang or the answers get generic | The LLM quota is probably exhausted. Check the backend log, then wait or switch model |
| A red dot in the header | The backend or a database is down: check `/api/health` |
| *"This thread is already running…"* / *"waiting for plan approval"* | Expected (HTTP 409). Wait for the run to finish, or answer the plan dialog |

## Project status

| Part | Phases | Status |
|---|---|---|
| Backend | B0–B11: environment, config, database tools, agents, graph, memory and human in the loop, API, tests and evaluation | ✅ Done |
| Backend | B12: Docker | ⬜ Optional, not started |
| Frontend | F1–F7: setup, app shell, threads, streaming, results, plan approval, polish and accessibility | ✅ Done |
| Frontend | F8: end-to-end tests and Docker | ⬜ Optional, not started |

## Further documentation

- [`docs/HOW_IT_WORKS.md`](docs/HOW_IT_WORKS.md): **start here**: what the project does and how it works, in plain language with no code
- [`docs/FLOWCHARTS.md`](docs/FLOWCHARTS.md): 14 Mermaid diagrams (flowcharts, sequence and state diagrams): the agent graph, supervisor routing, the LangGraph engine loop, each agent, pause/resume, the SSE event order and the frontend data flow
- [`docs/FUNCTIONALITY.md`](docs/FUNCTIONALITY.md): **how the code works**: a question's journey end to end, every agent, the state, streaming, and every frontend feature
- [`backend/README.md`](backend/README.md): backend setup, architecture, testing, evaluation and LangSmith
- [`frontend/README.md`](frontend/README.md): frontend scripts, usage and architecture
- [`docs/BACKEND_PLAN.md`](docs/BACKEND_PLAN.md): the backend design, the API contract and the decisions log
- [`docs/FRONTEND_PLAN.md`](docs/FRONTEND_PLAN.md): the frontend design, the phase tracker and the decisions log
