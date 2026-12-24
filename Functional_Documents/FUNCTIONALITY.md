# CineScope AI — How the code works

This guide explains **how CineScope AI works inside**: what happens, in which file, from the
moment you type a question until the report appears. Read it top to bottom once. After that,
use [Section 13, "Where to look when…"](#13-where-to-look-when) to jump straight to the code
you need.

For pictures of the same flows, see [`FLOWCHARTS.md`](FLOWCHARTS.md).

It describes the code as it is now. For the original design and the reasons behind each
choice, see `BACKEND_PLAN.md` and `FRONTEND_PLAN.md`. Their decisions logs (Section 11) record
every deviation.

---

## Contents

1. [The big picture](#1-the-big-picture)
2. [Key ideas you need first](#2-key-ideas-you-need-first)
3. [The journey of one question (end to end)](#3-the-journey-of-one-question-end-to-end)
4. [Backend: startup, configuration and databases](#4-backend-startup-configuration-and-databases)
5. [Backend: the shared state](#5-backend-the-shared-state)
6. [Backend: the graph and every agent](#6-backend-the-graph-and-every-agent)
   - [6.10 LangGraph execution, step by step](#610-langgraph-execution-step-by-step)
7. [Backend: memory, threads and history](#7-backend-memory-threads-and-history)
8. [Backend: the API and SSE streaming](#8-backend-the-api-and-sse-streaming)
9. [Frontend: structure and state](#9-frontend-structure-and-state)
10. [Frontend: every feature, how it works](#10-frontend-every-feature-how-it-works)
11. [Error handling, end to end](#11-error-handling-end-to-end)
12. [Safety and limits](#12-safety-and-limits)
13. [Where to look when…](#13-where-to-look-when)
14. [Glossary](#14-glossary)

---

## 1. The big picture

CineScope AI has **two programs** that talk over HTTP:

```
┌──────────────────────── Browser: React app (frontend/) ────────────────────────┐
│ Sidebar: threads │ Chat: plan, agent timeline, short answer │ Results: 4 tabs  │
└──────────┬──────────────────────────────────────────────▲─────────────────────┘
           │ REST: threads, health, schema                │ SSE: live events
           │ POST /api/chat, /api/chat/resume ────────────┘
┌──────────▼──────────────── Python: FastAPI (backend/) ─────────────────────────┐
│  API routes ──► LangGraph graph (planner → approval → supervisor ⇄ workers     │
│                 → writer ⇄ critic) ──► converted to SSE events                 │
└──────┬───────────────────────────┬──────────────────────────┬─────────────────┘
       │ read-only SQL             │ checkpoints + threads     │ web search / LLM
┌──────▼───────┐          ┌────────▼─────────┐        ┌───────▼──────────────┐
│ dvdrental DB │          │ cinescope_app DB │        │ Tavily/DDG · Gemini… │
└──────────────┘          └──────────────────┘        └──────────────────────┘
```

- The **backend** (`backend/app/`) does all the thinking. It runs a **LangGraph** graph of
  AI agents that query the database, search the web, analyse the results and write a report.
- The **frontend** (`frontend/src/`) shows the work while it happens. It keeps no logic about
  agents; it **draws the events** the backend sends.
- **Two databases.**
  - `dvdrental` is the business data. The agents only ever read it.
  - `cinescope_app` is the app's own memory: saved conversations and paused runs.

---

## 2. Key ideas you need first

| Idea | What it means here |
|---|---|
| **LLM** | The language model (Gemini by default). Every "agent" is ordinary Python code that calls the LLM with a prompt and uses its answer. |
| **Structured output** | Instead of free text, the LLM is asked for an object matching a Pydantic class (for example `Plan`, `RouteDecision` or `GeneratedSQL`). The code then works with real fields, not text it has to parse. These classes are in `agents/schemas.py`. |
| **LangGraph graph** | A flowchart that runs. Each box (a *node*) is an async Python function that takes the **state** and returns the fields it changed. Arrows (*edges*) say what runs next, and *conditional edges* choose the next box with a small function (a *router*). |
| **State** | One dictionary shared by all nodes: the question, the plan, the SQL results, the report and so on. See Section 5. |
| **Reducer** | The rule for merging a node's update into the state. Some fields are *replaced*; list fields are *appended to*. |
| **Thread** | A conversation. Its id (`thread_id`) is the key under which LangGraph saves the state. |
| **Turn** | One question and its answer inside a thread. Each turn gets a `turn_id`. |
| **Checkpointer** | LangGraph's saver. After every node it writes the whole state to Postgres, which is what gives the app memory and makes pause/resume possible. |
| **Interrupt** | LangGraph's pause button. `interrupt()` stops the graph and saves it, and `Command(resume=…)` continues it later. Plan approval uses this. |
| **SSE** | Server-Sent Events: one HTTP response that stays open while the server writes `event: … / data: …` messages into it. This is how the live progress reaches the browser. |

---

## 3. The journey of one question (end to end)

The example question is *"Which film categories earn the most revenue, and are they trending
in streaming?"*, with plan approval **on**.

### In the browser

1. **You press Enter.** `ChatInput` (`components/chat/ChatInput.tsx`) calls `onSend`. That is
   `ChatPage.handleSend` (`pages/ChatPage.tsx`), which calls `send()` from the
   `useChatStream` hook (`hooks/useChatStream.ts`).
2. **`send()` prepares the run.**
   - If you're on the "New chat" page, it first creates a thread with `POST /api/threads` and
     the URL becomes `/t/<id>`.
   - It calls `uiStore.beginRunView()` so the results panel follows the new run.
   - It calls `runStore.startRun(threadId, question)`, which makes an empty "live run" with
     the status `streaming`.
   - It opens the stream: `startChatStream()` in `api/stream.ts` POSTs `/api/chat` using
     `fetch-event-source`. The body is `{thread_id, message, require_approval: true}`.

### In the backend

3. **`POST /api/chat`** (`api/routes_chat.py`):
   - It rejects the request with **409** if the thread is waiting for an approval or is
     already running.
   - It records the thread in the `threads` table (the first message becomes the title).
   - It calls `stream_run(graph, input, config)` (`graph/streaming.py`) and returns it as an
     SSE response.
4. **`stream_run`** sends `run_start`, then runs the graph and turns everything the graph
   reports into SSE events (Section 8).
5. **`planner` node** (`agents/supervisor.py → planner_node`):
   - It creates a new `turn_id` and clears the per-turn fields.
   - It asks the LLM for a `Plan`: 1–6 steps plus `needs_sql`, `needs_research` and
     `needs_analysis`.
   - The browser receives the **`plan`** event.
6. **`approval_gate` node** calls `interrupt({"type": "plan_approval", "plan": [...]})`.
   - The graph **stops**, and its state is saved in Postgres.
   - The browser receives **`interrupt`**, then **`done`**. The HTTP response ends.

### Back in the browser

7. The run status becomes `awaiting_approval`, and `usePlanApproval` opens the
   **`PlanApprovalDialog`**. Say you delete the research step and click **Approve with edits**.
8. `resume("edit", steps)` POSTs **`/api/chat/resume`** with `{decision: "edit", plan: [...]}`,
   which opens a second SSE stream.

### Back in the backend

9. `/chat/resume` continues the saved graph with `Command(resume=…)`. The `approval_gate` runs
   again from its top, and this time `interrupt()` *returns* your decision.
   - With an edit, it stores the new plan and sets `plan_edited = True`.
   - It recomputes `plan_needs` from the words of your steps.
10. **`supervisor` ⇄ workers loop.**
    - Before each worker, the supervisor asks the LLM for a `RouteDecision` (which agent next,
      and with what task).
    - **Code guards** then check that choice (Section 6.3). Because you removed the research
      step, a choice of `research_agent` is redirected.
    - Each worker runs, appends its results to the state, and goes back to the supervisor.
    - The browser sees `agent_start` / `agent_end` for each one, plus `sql`, `chart` and
      `insights` events with the results.
11. **`writer`** streams the report. Each LLM token becomes a **`token`** event, so the report
    types itself out in the Report tab.
12. **`critic`** checks the report against the data and sends a **`review`** event.
    - If it's rejected, the writer runs again (at most `MAX_REVISIONS` more times).
    - When it's approved, the graph ends.
13. `stream_run` sends **`final`** (the report plus its sources), then **`done`**.

### The browser finishes up

14. `runStore` marks the run `done`, and `useChatStream` refetches the thread
    (`GET /api/threads/<id>`). The saved turn arrives from the server and replaces the live
    one, with no duplicate. The follow-up chips appear.

---

## 4. Backend: startup, configuration and databases

### 4.1 Starting up — `run.py` and `app/main.py`

- **`run.py`** starts Uvicorn with `loop="asyncio:SelectorEventLoop"`. On Windows the default
  loop (Proactor) doesn't work with psycopg's async mode, so always start with
  `uv run python run.py`.
- **`main.py → lifespan()`** runs once at startup:
  1. `setup_logging()` and `configure_tracing()` (LangSmith, only if enabled).
  2. `create_pools()` (`db/connection.py`) opens **two connection pools**:
     - `dvd`: the `dvdrental` database as the read-only user `cinescope_ro`.
     - `app`: the `cinescope_app` database (checkpoints and threads).
  3. `create_checkpointer()` creates the LangGraph checkpoint tables and the `threads` table.
  4. It warms caches: `get_schema_summary()` and `get_data_date_range()`, which the prompts
     use.
  5. `build_graph(checkpointer)` compiles the graph once and keeps it in `app.state.graph`.
  6. `app.state.active_threads = set()` tracks which threads are running right now.
- **`create_app()`** adds CORS (so the browser at port 5173 may call port 8000) and mounts the
  routers under `/api`.

### 4.2 Configuration — `app/config.py`

`Settings` (pydantic-settings) reads `backend/.env`. `get_settings()` returns one cached copy.
These are the limits that matter most:

| Setting | Default | Used by |
|---|---|---|
| `MAX_SQL_RETRIES` | 3 | SQL agent: how many times it may fix a failing query |
| `MAX_SUPERVISOR_STEPS` | 8 | Supervisor: after this, it must go to the writer |
| `MAX_REVISIONS` | 2 | Critic: how many rewrites the writer gets |
| `SQL_ROW_LIMIT` | 200 | SQL guard: the `LIMIT` added to every query |
| `LLM_ROW_LIMIT` | 50 | How many rows are shown to the LLM (all rows still go to the UI and charts) |
| `SQL_TIMEOUT_MS` | 10 000 | Database statement timeout |
| `REQUIRE_PLAN_APPROVAL_DEFAULT` | false | Approval when the request doesn't say |

### 4.3 The LLM — `app/llm/factory.py`

`get_llm(streaming=False)` builds the chat model from `LLM_PROVIDER` / `LLM_MODEL`
(`google_genai`, `anthropic`, `openai` or `azure_openai`) with LangChain's `init_chat_model`.
Agents never import a provider class, so switching models is only a `.env` change. A missing
key raises `LLMConfigError` with a readable message.

### 4.4 Database tools — `app/db/`

| File | What it does |
|---|---|
| `connection.py` | The two async pools (`dvd`, `app`); `get_pools()` gives them to any module |
| `sql_tools.py` | `get_schema_summary()`, `get_table_schema()` (columns, types and sample rows, cached), `get_data_date_range()`, and **`run_query(sql)`** (guard → execute → JSON-safe rows; errors are returned, never raised) |
| `sql_guard.py` | **`validate_sql(sql, row_limit)`**: the safety gate for every LLM-written query (Section 12) |
| `serialization.py` | `to_json_safe()`: turns `Decimal`, dates and the like into JSON values |

---

## 5. Backend: the shared state

**File:** `app/agents/state.py`. `AgentState` is the dictionary every node reads and updates.

| Group | Fields | Merge rule |
|---|---|---|
| Conversation | `messages` | `add_messages`: appends; a message with the same `id` replaces the old one |
| Current question | `question`, `turn_id`, `plan`, `plan_needs`, `next_agent`, `next_task`, `steps_taken`, `plan_approved`, `plan_edited` | **replaced** |
| Results | `sql_results`, `research_findings`, `charts` | **appended** (`operator.add`) |
| Citations | `sources` | **`merge_sources`**: appended, with duplicate URLs dropped per turn |
| Report | `insights`, `final_report`, `review_feedback`, `revision_count`, `review_approved`, `review_issues` | **replaced** |

The item types are:
- **`SQLResult`**: `task, sql, columns, rows, row_count, summary, error, turn_id`.
- **`Finding`**: `task, summary, sources, turn_id`.
- **`ChartSpec`**: `id, title, figure, turn_id`.
- **`Source`**: `title, url, turn_id`.

### How turns stay separate

A thread's state lives on between questions, so the result lists keep growing.

- Each worker **stamps** its items with the current `turn_id` (`stamp()`).
- Every agent reads only this turn's items through **`current_turn(state, "sql_results")`**.
- Old turns' results stay in the state, and `memory/history.py` uses that to rebuild the
  conversation.

### Conversation memory for follow-ups

`recent_history(state)` takes the **last 3 question/answer pairs** from `messages`. Each answer
is cut to 700 characters, its Sources section is removed, and cancelled turns are skipped. It
is added to the planner, supervisor and SQL prompts, so *"now only for store 2"* makes sense
to them.

---

## 6. Backend: the graph and every agent

### 6.1 The graph — `app/graph/builder.py`

```
START → planner → approval_gate ──approved──► supervisor ──► sql_agent ──┐
                       │                          ▲    ├──► research_agent┤
                   cancelled                      │    ├──► analyst ─────┤
                       ▼                          └────┴─────────────────┘
                      END                              └──► writer → critic ──approved──► END
                                                                ▲         │
                                                                └─revise──┘
```

- **`build_graph()`** adds each node wrapped in **`instrument()`**, which sends
  `agent_start` / `agent_end` with the duration (Section 8.2). It wires the edges above and
  compiles the graph with the checkpointer.
- **`make_input(question)`** returns `{"question", "messages": [HumanMessage]}`.
- **`run_config(thread_id, require_approval)`** sets `configurable.thread_id`,
  `configurable.require_approval` and `recursion_limit = 50`, a safety net.
- **`resume_config()`** always keeps `require_approval=True`. On resume, the gate runs again
  from its top; if approval were off, it would skip `interrupt()` and never read your answer.

### 6.2 Planner — `agents/supervisor.py → planner_node`

1. Creates `turn_id = uuid4().hex`.
2. `make_plan()` asks the LLM for a **`Plan`** (structured output) using `PLANNER_PROMPT`,
   which lists the agents and includes the conversation history.
3. `plan_needs(plan)` turns the three booleans into a list such as `["sql", "research"]`.
4. It returns the plan, the needs and **`turn_reset()`** (zeroed counters, an empty report and
   so on).
5. **If the LLM fails**, it uses a safe default plan: "query the database, write the answer"
   (SQL only).

### 6.3 Approval gate and supervisor — `agents/supervisor.py`

**`approval_gate_node`**

- If `require_approval` is off, it returns `{"plan_approved": True}` and the run continues.
- Otherwise it calls `interrupt(...)` and the run pauses. On resume, **`parse_decision()`**
  turns your answer into one of:
  - `approve` → continue with the same plan.
  - `edit` → the plan is replaced, `plan_edited = True`, and `plan_needs` is recomputed by
    **`needs_from_steps()`**. That function matches keywords: *database, revenue, film,
    category…* mean SQL; *research, web, market, trend…* mean research; *analyze, chart,
    compare…* mean analysis.
  - `reject` (and anything unclear, which is treated as a rejection) →
    `cancelled_update()` sets `final_report = "Request cancelled by user."` and the graph ends.

**`supervisor_node`** runs before every worker:

1. **`decide()`** asks the LLM for a **`RouteDecision`** (`next_agent`, `task`, `reasoning`).
   It is shown the question, the plan, **`describe_progress()`** (what this turn has produced
   so far) and the step count. For an edited plan, it also gets a note saying the plan must be
   followed.
2. If the LLM fails, or the step limit is close, it uses **`fallback_route()`** instead. That is
   a fixed order driven by `plan_needs`: SQL until one query succeeds (at most 3 failures),
   then research, then analysis, then the writer.
3. **`apply_guards()`** then corrects the decision in code, whatever the LLM said:
   - **Step limit** reached → the writer.
   - **Analyst before any successful SQL** → the SQL agent first (or the writer if SQL keeps
     failing).
   - **The same agent with the same task twice in a row** → `fallback_route()` (or the writer).
   - **Edited plan:** an agent whose kind of work isn't in `plan_needs` → `fallback_route()`,
     which only picks needed work. This is what makes an edited plan binding.
4. It returns `next_agent`, `next_task` and `steps_taken + 1`.
   `route_from_supervisor()` reads `next_agent` and follows that edge.

### 6.4 SQL agent — `agents/sql_agent.py` (a subgraph)

The SQL agent is its own small graph with its own state (`task`, `sql`, `error`, `retries`,
`result`, …):

```
load_schema → generate_sql → validate_sql ──ok──► execute_sql ──ok──► summarize_result → END
                                  │                    │
                               error                 error
                                  ▼                    ▼
                    fix_sql (if retries < MAX) ◄───────┘ ──► back to validate_sql
                                  │
                    fail_gracefully (if retries are used up) → END
```

| Node | What it does |
|---|---|
| `load_schema` | Builds the prompt context: the schema summary, plus the details (columns, types, sample rows) of all 15 base tables |
| `generate_sql` | The LLM returns **`GeneratedSQL`**, guided by `SQL_RULES` and few-shot examples. If the LLM call fails, the error goes on to the fix step |
| `validate_sql` | Runs **`sql_guard.validate_sql`**. If the SQL is unsafe or broken, the reason becomes `error` |
| `execute_sql` | `sql_tools.run_query()` as `cinescope_ro`. Database errors and timeouts come back as text |
| `fix_sql` | Shows the LLM the task, the failed SQL and the exact error, and gets corrected SQL. `retries += 1` |
| `summarize_result` | The LLM summarizes the first 50 rows in 1–2 sentences and notes any truncation. The output is one `SQLResult` |
| `fail_gracefully` | After `MAX_SQL_RETRIES`, it returns a `SQLResult` with `error` set. It never crashes the main graph |

**`sql_agent_node(state)`** is the wrapper the main graph calls. It runs the subgraph with
`{"task": state["next_task"], "history": …}`, stamps the result with the `turn_id`, and turns
any crash into an error result. A failed query reaches the browser as a `sql` event with an
error, plus a *recoverable* `error` event. The run continues, and the supervisor may try again.

### 6.5 Research agent — `agents/research_agent.py`

1. **`make_queries(task)`**: the LLM writes 2–3 search queries (`SearchQueries`).
2. **`web_search()`** runs them in parallel with `asyncio.gather`, using **Tavily**. If Tavily
   fails, or `SEARCH_PROVIDER=duckduckgo`, it falls back to **DuckDuckGo** (`ddgs`).
3. **`merge_hits()`** removes duplicate URLs, and `format_results()` numbers the hits for the
   prompt.
4. The LLM writes a 150–250 word summary that cites the hits as `[n]`.
5. **`renumber_citations()`** removes citation numbers that don't match a real hit and
   renumbers the rest in the order they're cited. So `[n]` in the summary is always
   `sources[n-1]`, with real URLs and no invented links.
6. It returns one `Finding` and its `sources`, both stamped with the `turn_id`.

### 6.6 Analyst — `agents/analyst_agent.py`

1. `usable_results()` keeps this turn's successful SQL results, and `format_results()` shows
   them to the LLM.
2. The LLM returns **`AnalysisOutput`**: 3–5 insights and 0–3 **chart specs**. A spec names a
   chart type (`bar`, `line`, `pie` or `scatter`) and the columns to use. **The LLM never
   writes code.**
3. For each spec, **`build_chart()`**:
   - loads *all* rows of the chosen result into a pandas DataFrame;
   - checks that the columns exist and that y is numeric;
   - builds the figure with `plotly.express`;
   - converts it to plain JSON (`figure_to_json`, which strips the base64 arrays and the
     template).

   Bad specs are skipped. Table charts are skipped too, because the Data tab already shows
   tables.
4. It returns `insights` and `charts`. The browser receives one `chart` event per chart and
   one `insights` event.

### 6.7 Writer — `agents/writer_agent.py`

1. **`build_writer_messages()`** collects this turn's evidence: the SQL results
   (`format_sql_results`), the research findings and the insights. Each finding's citations
   are converted to the thread's shared source numbering by **`globalize_citations`**. If the
   critic sent feedback, it is added as well.
2. The LLM is created with **`streaming=True`**, so each token goes out as a `token` event
   while the report is written.
3. **`finalize_report()`** cleans the result:
   - it removes `[n]` citations that don't exist;
   - it removes any "Sources" section the LLM wrote;
   - it appends a correct `## Sources` list built from the real, cited sources.
4. If the LLM fails, **`fallback_report()`** builds a plain report from the SQL summaries and
   findings.
5. It returns `final_report`, plus an `AIMessage` with the id `report-<turn_id>`. The fixed id
   means a revision *replaces* the earlier draft in `messages` instead of adding a second one.

### 6.8 Critic — `agents/critic_agent.py`

- The LLM returns a **`CriticVerdict`**: `analysis` (its reasoning, written first so it
  checks the numbers before it decides), `approved` and `issues`. It checks whether the report
  answers the question, whether the numbers match the SQL results, whether outside claims are
  cited, and whether anything is invented or missing. When the report isn't approved, the
  issues become the writer's `review_feedback`.
- It returns `review_approved`, `review_issues`, `review_feedback` and
  `revision_count + 1`, and the browser gets a `review` event.
- **`route_from_critic()`** returns:
  - **approved** → END;
  - **revise** → back to the writer;
  - **approved** anyway once `revision_count > MAX_REVISIONS`, so the loop always ends.

### 6.9 Prompts — `agents/prompts.py`

All prompt text lives in one file:
- the planner, supervisor and agent descriptions;
- the SQL generator, fixer and summary prompts, with the SQL rules and few-shot examples;
- the research, analyst, writer and critic prompts;
- `EDITED_PLAN_NOTE` and `CONVERSATION_HISTORY`.

To change *how an agent behaves*, edit its prompt here.

### 6.10 LangGraph execution, step by step

Sections 6.1–6.9 describe *what* each node does. This section explains *how LangGraph runs
them*: the loop inside `graph.astream()`, what is saved when, and how pause and resume work.
For a diagram of this loop, see [`FLOWCHARTS.md`](FLOWCHARTS.md) (Diagram 4).

#### The engine loop

A compiled LangGraph graph runs as a loop of **steps** (LangGraph calls them *super-steps*).
In CineScope AI exactly one node runs per step, because no edge fans out to two nodes at once.
Every step does the same five things:

| # | What LangGraph does | In CineScope AI |
|---|---|---|
| 1 | **Pick the node(s) to run**, from the edges triggered in the previous step | e.g. after `sql_agent`, the fixed edge triggers `supervisor` |
| 2 | **Call the node** with the current state | e.g. `supervisor_node(state)`, wrapped by `instrument()`, which first writes `agent_start` |
| 3 | **Merge the node's return value** into the state with each field's reducer | `next_agent` is replaced; `sql_results` is appended to (Section 5) |
| 4 | **Save a checkpoint** of the whole state in Postgres, under the run's `thread_id` | One new row in the checkpoint tables per step |
| 5 | **Follow the node's edges.** For a conditional edge, call its router with the *updated* state | `route_from_supervisor(state)` returns `"sql_agent"`, so `sql_agent` runs in the next step |

The loop stops when:
- an edge leads to **END** (finished);
- a node calls **`interrupt()`** (paused);
- an exception escapes a node (failed; `stream_run` turns it into an `error` event);
- **`recursion_limit`** (50 steps) is reached. LangGraph then raises `GraphRecursionError`.
  The agent limits (`MAX_SUPERVISOR_STEPS`, `MAX_REVISIONS`) end every run long before that.

After each step, `astream()` hands out what happened through the three stream modes that
`stream_run` asked for:
- `updates`: each node's returned fields;
- `messages`: LLM tokens as they arrive;
- `custom`: the `agent_start` / `agent_end` events.

#### How a run starts

`graph.astream(input, config)` with `config.configurable.thread_id = "<id>"` does this:

1. **Load** the thread's latest checkpoint. For a new thread there is none, so the state
   starts empty.
2. **Apply the input** `{"question": …, "messages": [HumanMessage(…)]}` with the reducers:
   `question` is replaced and the message is appended to the old conversation. This is saved
   as an **"input" checkpoint**.
3. **Follow `START → planner`.** From here on, the engine loop above runs.

That's why a follow-up question sees the earlier conversation: the old state is still there,
and the planner starts a new turn on top of it (Section 5).

#### A full trace: "How many films are there?" (approval off)

This shows each step's node, what it returns (merged into the state), and the router's
choice. The values are examples.

| Step | Node | Returns (merged into the state) | Next |
|---|---|---|---|
| — | *input* | `question = "How many films are there?"`, `messages += [Human]` | `START → planner` (fixed edge) |
| 1 | `planner` | `turn_id = "a1b2…"`, `plan = ["Query the database for the number of films", "Write the answer"]`, `plan_needs = ["sql"]`, plus `turn_reset()`: `steps_taken = 0`, `final_report = ""`, `revision_count = 0`, … | `planner → approval_gate` (fixed) |
| 2 | `approval_gate` | `plan_approved = True` (approval is off, so no `interrupt()`) | `route_after_approval` → `"approved"` → `supervisor` |
| 3 | `supervisor` | `next_agent = "sql_agent"`, `next_task = "Count all films"`, `steps_taken = 1` | `route_from_supervisor` → `sql_agent` |
| 4 | `sql_agent` | `sql_results += [{task, sql: "SELECT COUNT(*) …", rows: [[1000]], summary, turn_id: "a1b2…"}]` (the subgraph runs inside this one step) | `sql_agent → supervisor` (fixed) |
| 5 | `supervisor` | `next_agent = "writer"`, `next_task = "Write the report."`, `steps_taken = 2` | `route_from_supervisor` → `writer` |
| 6 | `writer` | `final_report = "There are 1,000 films…"`, `messages += [AI(id="report-a1b2…")]` (tokens streamed while it ran) | `writer → critic` (fixed) |
| 7 | `critic` | `review_approved = True`, `review_issues = []`, `review_feedback = ""`, `revision_count = 1` | `route_from_critic` → `"approved"` → **END** |

After step 7, `stream_run` reads the saved state for this turn's sources, then sends `final`
and `done`. The thread now has a checkpoint for the input, one just before `planner`, and
one after every step. `build_turns()` later reads them back to show this turn in the history (Section 7).

**If the critic had rejected the report** in step 7, `route_from_critic` would have returned
`"revise"`:
- step 8 would run `writer` again, this time with `review_feedback` in its prompt;
- its `final_report` would *replace* the old one, and its message (same id) would replace
  the old message;
- step 9 would run `critic` again with `revision_count = 2`;
- after `MAX_REVISIONS` rewrites, the router returns `"approved"` whatever the verdict.

#### Inside a node: the SQL subgraph

`sql_agent_node` calls `sql_subgraph.ainvoke({"task": …, "history": …})`. The subgraph is a
second compiled graph with its own state (`task`, `sql`, `error`, `retries`, `result`). It runs
its own engine loop: `load_schema → generate_sql → validate_sql → …`, looping through
`fix_sql` on errors (Section 6.4).

For the **main** graph, all of that is **one step**:
- the main state never sees `retries` or `error`;
- it only receives the `sql_results` list the wrapper returns.

Because `stream_run` streams with `subgraphs=True`, the subgraph's inner updates also arrive
(with a non-empty *namespace*). `stream_run` ignores them and only turns **root-graph**
updates into events (`if mode == "updates" and not namespace`).

#### Pausing: how `interrupt()` works

With approval **on**, step 2 goes differently:

1. `approval_gate_node` calls `interrupt({"type": "plan_approval", "plan": [...]})`.
2. `interrupt()` doesn't return. It **raises** a special signal (`GraphInterrupt`, a
   `GraphBubbleUp`).
   - `instrument()` lets it through and reports `agent_end` with status `ok`, because a pause
     isn't an error.
3. LangGraph catches it and **saves a checkpoint** that records:
   - that `approval_gate` still has to run (`state.next == ("approval_gate",)`);
   - the interrupt's value (the plan).
4. The stream yields an `__interrupt__` update, which `stream_run` sends as the **`interrupt`**
   event, and then `astream()` ends. `stream_run` sends `done`. **Nothing is running any
   more**, and the paused graph exists only as that checkpoint in Postgres. It survives a
   server restart.
5. Meanwhile `graph.aget_state(config).interrupts` is non-empty. That's how:
   - `/chat` knows to answer 409;
   - `GET /threads/{id}` returns the plan as `pending_interrupt`.

#### Resuming: how `Command(resume=…)` works

`/chat/resume` calls `graph.astream(Command(resume={"decision": "edit", "plan": [...]}),
resume_config(thread_id))`:

1. LangGraph loads the paused checkpoint and sees that `approval_gate` must run.
2. It runs **`approval_gate_node` again from its first line.** This time the
   `interrupt(...)` call *returns* the resume value instead of raising.
   - The code before `interrupt()` runs twice, so the gate does no LLM work there. The plan
     was made in the separate `planner` node.
   - `resume_config` keeps `require_approval=True`. Otherwise this second run would skip
     `interrupt()` and approve without reading your answer.
3. `parse_decision()` reads the value, the gate returns its update, and the engine loop
   carries on as normal:
   - **approve** or **edit** → `route_after_approval` returns `"approved"` → `supervisor`.
     With an edit, the new `plan` and `plan_needs` are already in the state.
   - **reject** → `final_report = "Request cancelled by user."` → `"cancelled"` → END.
     `stream_run` sends that text as `final`.

The resumed run is **the same turn**. The `turn_id` from step 1 is kept, so its results are
grouped with the original question.

#### What is saved, and what it's used for

| Saved checkpoint | Written when | Used by |
|---|---|---|
| "input" checkpoint, and the one just before `planner` | A new question is applied | Skipped by `build_turns()`: they hold the new question but still the old `turn_id` |
| One checkpoint per step | After every node | Follow-up questions (the conversation lives on); `build_turns()` reads each turn's question, plan and report |
| Checkpoint with a pending interrupt | At `interrupt()` | `/chat` 409, `pending_interrupt` in the API, resuming after a reload or restart |

---

## 7. Backend: memory, threads and history

**Files:** `app/memory/checkpointer.py`, `app/memory/history.py`, `app/api/routes_threads.py`

### The two kinds of storage

| Storage | Holds | Written by |
|---|---|---|
| **Checkpoint tables** (LangGraph's `AsyncPostgresSaver`) | The full `AgentState` after every node, per `thread_id`, including a paused interrupt | LangGraph, automatically |
| **`threads` table** | `thread_id`, `title`, `created_at`, `updated_at` (what the sidebar lists) | `create_thread()`, `upsert_thread()` |

- **`upsert_thread()`** runs on every `/chat`. It creates the row if needed, sets the title
  from the first message (60 characters at most), and updates `updated_at` so the thread moves
  to the top of the list.
- **`delete_thread()`** removes the row *and* the thread's checkpoints.

### Rebuilding a conversation for the UI — `build_turns()`

The latest state has every turn's *list* items (tagged with `turn_id`), but only the
*latest* question, plan and report. So `build_turns()`:

1. walks the **checkpoint history** from newest to oldest;
2. records the question, plan, insights and final report from the newest snapshot of each
   `turn_id`, skipping the "input" snapshots that already hold a new question but still the
   old `turn_id`;
3. attaches each turn's `sql_results`, `research_findings`, `charts` and `sources` from the
   latest state, filtered by `turn_id`;
4. returns the turns oldest first, plus **`pending_interrupt`** (the waiting plan, if any).

`GET /api/threads/{id}` returns exactly that. It's how the app reloads history and brings
back a waiting plan after a page reload.

---

## 8. Backend: the API and SSE streaming

### 8.1 Routes — `app/api/`

| Route | File | Notes |
|---|---|---|
| `GET /api/health` | `routes_health.py` | `{status: ok/degraded, db, llm_provider}` (used by the header's dot) |
| `GET /api/schema` | `routes_schema.py` | Tables and columns (the schema explorer) |
| `GET /api/suggested-questions` | `routes_schema.py` | Questions for the empty state |
| `POST/GET/DELETE /api/threads…` | `routes_threads.py` | Create, list, read (via `build_turns`) and delete |
| `POST /api/chat` | `routes_chat.py` | Ask a question → SSE |
| `POST /api/chat/resume` | `routes_chat.py` | Answer a plan approval → SSE |

Request and response models are in `api/schemas.py`. `ChatRequest.message` must be 1–2000
characters. `ResumeRequest` needs a non-empty `plan` (at most 10 steps) when the decision is
`edit`.

**One run per thread.**
- `claim_thread()` adds the id to `app.state.active_threads`; a second request for it gets
  **409**.
- `released()` removes the id when the stream ends or the browser disconnects.
- `/chat` also returns 409 while a plan is waiting, and `/chat/resume` returns 409 when
  nothing is waiting.

### 8.2 From graph to events — `app/graph/streaming.py`

`stream_run()` calls `graph.astream(..., stream_mode=["updates", "messages", "custom"],
subgraphs=True)` and translates three kinds of output:

| Graph output | Becomes |
|---|---|
| `custom`: what `instrument()` writes before and after each node | `agent_start {agent, task}` and `agent_end {agent, status, duration_ms}` |
| `messages`: LLM tokens, kept only from the `writer` node | `token {text}` |
| `updates`: what each root-graph node returned | `plan`, `sql` (+ a recoverable `error` for a failed query), `research`, `chart`, `insights`, `review` |
| `__interrupt__` | `interrupt {type: "plan_approval", plan}` |

When the graph finishes without an interrupt, it sends **`final {report, sources}`**, with the
sources read from the saved state for this turn. **`done`** is always the last event, even
after a crash: a crash first sends `error {recoverable: false}`. The planner reports as the
`supervisor` agent, and `describe_task()` writes the task text shown in the timeline.

The order the browser sees:

```
run_start → plan → [interrupt → done]                      (paused for approval)
run_start → agent_start/agent_end … sql … research … chart … insights …
          → token × N → review → (token × N → review)? → final → done
```

---

## 9. Frontend: structure and state

### 9.1 Layers

```
main.tsx       providers: QueryClient, router, tooltips, toasts, ErrorBoundary
 └ App.tsx     routes: "/" and "/t/:threadId" → ChatPage, anything else → "/"
    └ ChatPage reads the thread (Query) + the live run (runStore), builds the panel content
       └ AppShell: Sidebar | ChatView | InsightsPanel   (+ the approval dialog)
```

| Folder | Role |
|---|---|
| `api/` | Talking to the backend. `client.ts` (`apiFetch`, `ApiError`), `threads.ts` and `meta.ts` (TanStack Query hooks), `stream.ts` (SSE) |
| `store/` | Zustand stores: `uiStore` (preferences and what's shown), `runStore` + `runReducer` (the live run) |
| `hooks/` | `useChatStream` (send, resume, stop), `usePlanApproval`, `useAutoScroll`, `useShortcuts`, `useTheme` |
| `components/` | `layout/`, `chat/`, `agents/`, `approval/`, `results/`, `common/`, `ui/` (shadcn) |
| `lib/` | Pure helpers with no React: formatting, citations, CSV, plan rules, report trimming, motion, shortcuts |
| `types/api.ts` | TypeScript copies of the backend's JSON shapes and every SSE event |

### 9.2 Three kinds of state, kept apart

| State | Where | Examples |
|---|---|---|
| **Server data** (saved) | TanStack Query cache | thread list, thread history, health, schema, suggestions |
| **The live run** (temporary) | `runStore` (Zustand) | status, plan, steps, SQL results, draft report, error |
| **UI preferences and view** | `uiStore` (Zustand; theme, approval switch and sidebar state saved in `localStorage` under `cinescope-ui`) | selected tab, selected turn, mobile view |

**Why the run isn't in the Query cache:** the run changes dozens of times a second while
tokens stream in. A small store fed by a reducer is simpler and faster. When the run ends, the
history is simply refetched.

### 9.3 The run reducer — `store/runReducer.ts`

`reduceRunEvent(state, event)` is a **pure function**: it takes the current run and one event,
and returns the new run. Every SSE event goes through it (`runStore.applyEvent`).

| Event | Effect on the run |
|---|---|
| `run_start` | status → `streaming` |
| `plan` | `plan = steps` |
| `interrupt` | `plan`, `pendingApproval`, status → `awaiting_approval` |
| `agent_start` | adds a step `{agent, task, status: running, startedAt}`. A second writer start clears the draft, because it's a revision |
| `agent_end` | closes the last running step of that agent (`ok` / `error` + duration) |
| `sql` / `research` / `chart` | appended to `sqlResults` / `findings` / `charts` |
| `insights` | replaced |
| `token` | appended to `draftReport` |
| `review` | appended to `reviews` |
| `final` | `finalReport`, `sources`; the draft is cleared |
| `error` | recoverable: only `error` is set, and the run continues. Not recoverable: status → `error`, and running steps are marked as errors |
| `done` | `streaming` → `done` (other statuses are kept) |

`runStore` adds the actions `startRun`, `continueRun(editedPlan?)` (for resume),
`markStopped` and `reset`. The run remembers its `threadId` and `baseTurnCount`: how many
saved turns came before it.

### 9.4 Live run vs saved history — `lib/liveTurn.ts`

- **`visibleSavedTurns(thread, live)`**: while a run is live, it shows only the saved turns
  *before* it (`turns.slice(0, baseTurnCount)`). When the refetched history already contains
  the new turn, it isn't shown twice.
- **`turnFromRun(run)`**: converts the live run into the same `Turn` shape as a saved turn.
  The results panel can then draw both with the same components. While writing, it uses the
  draft as the report.

`ChatPage` treats the run as **live** only if `run.threadId` is the open thread. Switching
threads mid-run doesn't show the run in the wrong conversation.

---

## 10. Frontend: every feature, how it works

### Sending, streaming and stopping — `hooks/useChatStream.ts`, `api/stream.ts`

- **One stream at a time** for the whole app. The `AbortController` is kept outside React
  (`activeController`), so the route change from `/` to `/t/<id>` doesn't lose it.
- **`startChatStream` / `resumeChatStream`** use `fetchEventSource` (POST with a JSON body),
  check each event's name and JSON (`parseStreamMessage`), and keep running in a background
  tab (`openWhenHidden`).
- **Stop** aborts the request and calls `markStopped()`: running steps show "stopped". The
  server notices the disconnect and frees the thread.
- **Connection lost** (the stream closes without `done`) → a synthetic non-recoverable error.
- **After every stream**, `refreshHistory()` invalidates the thread and the thread list, which
  refetches them.

### The chat column — `components/chat/`

| Component | Shows |
|---|---|
| `EmptyState` + `SuggestedQuestions` | Welcome text and suggestions from `/api/suggested-questions`, with a database / web / combined icon (`lib/questionKind.ts`) |
| `MessageList` | Saved turns (`UserMessage` + `AssistantTurn`), then the live turn (`LiveTurn`), then the follow-up chips |
| `LiveTurn` | "Planning…", `PlanCard`, `AgentTimeline`, "Writing report… / Revising (round n)…", a yellow note for recoverable errors, a red banner with **Retry** for failed runs, "Stopped", the cancelled note, and the short answer |
| `AssistantTurn` | A saved answer. Clicking it selects that turn for the results panel |
| `ShortAnswer` | Only the report's **first paragraph** (`lib/report.ts`), counts ("2 queries · 1 chart · 5 sources") and **View report** |
| `UserMessage` | The question, with **Copy** and **Ask again** on hover or focus |
| `FollowUpChips` | "Break down by store", "Show monthly trend", "Compare with market trends". Shown after the latest answer when nothing is running or waiting |
| `ChatInput` | Auto-growing textarea: Enter sends, Shift+Enter adds a line, 2000 characters at most (a counter appears from 1500). **Stop** replaces Send while streaming |
| `components/agents/AgentTimeline`, `AgentStep` | One row per agent run: icon, name, task, a spinner or ✓ / ✗ / stopped, and the duration. The list is an `aria-live` region for screen readers |

### Auto-scroll — `hooks/useAutoScroll.ts`

- A `ResizeObserver` watches the chat content. While **following**, each growth scrolls the
  chat to the bottom.
- **Scrolling up** stops following. Only an upward scroll counts, because the app's own
  scrolling always goes down. **Jump to latest** then appears.
- Sending a message or switching threads starts following again.

### The results panel — `components/results/`

`InsightsPanel` has four tabs. A tab's badge shows its count, and an empty tab shows a
friendly message (`PanelEmptyState`). Which turn it shows is decided in `ChatPage`:
- the turn you selected;
- otherwise the live run;
- otherwise the latest saved turn.

| Tab | Component | Details |
|---|---|---|
| **Report** | `ReportView` | Markdown with tables (react-markdown + GFM), shown with a blinking cursor while streaming. `[n]` becomes a link with a tooltip showing the source (`lib/citations.ts`). Also: **Copy report**, **Download .md**, the critic's verdict (`ReviewStatus`), and a cancelled state |
| **Data** | `DataView` → `SqlResultCard` → `ResultTable` | Per query: task, summary, highlighted SQL (`CodeBlock`), and a table with a sticky header (50 rows, then **Show all** up to 200). **Export CSV** (`lib/csv.ts`) adds a BOM and CRLF line ends for Excel, and guards against formula injection. Loaded lazily |
| **Charts** | `ChartsView` → `PlotlyChart` | Plotly (4.6 MB) is **lazy-loaded** only when a chart is shown. `lib/plotlyTheme.ts` restyles the figure for light/dark mode, and a `ResizeObserver` resizes it. Insights are listed here too |
| **Sources** | `SourcesView`, `ResearchCard` | Each research finding (with its citations) and the numbered source list. Loaded lazily |

**Tab switching** (`uiStore`):
- When the writer starts, the panel opens the Report tab, unless you clicked a tab yourself
  during this run (`tabPickedByUser`).
- **View report** selects that turn, opens Report, and switches a phone to the Results view.

### Plan approval (human in the loop) — `components/approval/`, `hooks/usePlanApproval.ts`

- **Turning it on.** The **Plan approval** switch in the sidebar sets
  `uiStore.requireApproval`, which is sent as `require_approval` with each question.
- **The dialog opens** when the live run's status is `awaiting_approval`.
  `PlanApprovalDialog` shows the question and the steps in **`PlanStepsEditor`**, where you
  can edit, reorder, delete or add steps (at most 10 steps, 300 characters each).
- **The buttons:**
  - **Approve** sends `approve`. It is disabled once you've changed something, so edits are
    never silently dropped.
  - **Approve with edits** sends `edit` with the cleaned steps. Empty steps are dropped, and
    it's enabled only when the plan really changed and isn't empty (`lib/plan.ts`).
  - **Reject** sends `reject`.
- **Closing the dialog** with Esc or ✕ **doesn't reject**. It minimizes the plan to the
  **"Plan waiting for approval — Review"** banner above the input. The input stays locked
  until you decide.
- **After a reload or reopening the thread**, `GET /threads/{id}` returns `pending_interrupt`,
  and `restorePendingApproval()` rebuilds the waiting run, so the dialog comes back. The same
  happens when `/chat` returns 409 because a plan is waiting.
- **A rejected turn** is recognised by its report text, `Request cancelled by user.`. It shows
  as *"Cancelled by you"*, with the plan struck through.

### Sidebar and threads — `components/layout/`

- **`ThreadList`** groups conversations by Today, Yesterday, Previous 7 days and Older
  (`lib/threadGroups.ts`), and shows skeletons while loading.
- **`ThreadItem`** links to `/t/<id>`; deleting it opens `DeleteThreadDialog`.
- **New chat** creates a thread through the API and navigates to it.
- The sidebar also has the approval switch and the theme menu (light / dark / system).
- On narrow screens the sidebar becomes a sheet opened from the header.

### Header

- **Title.** It shows the thread title, and `AppShell` also sets the browser tab title.
- **`HealthIndicator`.** A dot that polls `/api/health` every 30 seconds: green when healthy,
  amber when the backend is up but the database is unreachable, red when the backend can't be
  reached. Its tooltip names the LLM provider.
- **`SchemaExplorer`.** A sheet with all tables and columns from `/api/schema` and a filter.
- **On phones:** a **Chat / Results** switch.

### Keyboard shortcuts — `hooks/useShortcuts.ts`, `lib/shortcuts.ts`

- **Ctrl/⌘+K** focuses the input (by its id, `chat-input`).
- **Ctrl/⌘+Shift+O** starts a new chat.

### Theme and accessibility

- **Theme.** `uiStore.theme` holds light, dark or system. `useApplyTheme()` sets the `dark`
  class on the page. A tiny script in `index.html` applies the saved theme before React
  loads, so there's no white flash.
- **Accessibility:**
  - Every icon button has an `aria-label`.
  - Focus rings are visible, and the agent timeline is a live region.
  - `prefers-reduced-motion` switches animations and smooth scrolling off (`index.css`,
    `lib/motion.ts`).
  - Lighthouse accessibility scores 100.

---

## 11. Error handling, end to end

| Where it fails | What happens |
|---|---|
| One SQL query fails | It is retried up to 3 times inside the SQL agent. If it still fails: a `sql` event with an `error` and a **recoverable** `error` event (the yellow note). The run continues |
| The LLM fails in an agent | Each agent has a fallback: a default plan, `fallback_route`, a plain SQL summary, `fallback_report`, and so on. The run continues |
| Web search fails | Tavily falls back to DuckDuckGo |
| The graph crashes | `stream_run` sends `error {recoverable: false}`, then `done`. The UI shows a red banner with **Retry** |
| The stream drops | The frontend adds a "connection was lost" error |
| 409 conflict | A waiting plan is restored. Otherwise the message is shown |
| 422 (invalid input) / network error | `ApiError` with a readable message. Failed mutations (create or delete a thread) show a toast |
| A React render crash | `ErrorBoundary` shows a fallback instead of a blank page |
| Failed requests | TanStack Query retries network errors, but never 4xx answers (`shouldRetry`) |

---

## 12. Safety and limits

**Three layers protect the database:**
1. **`sql_guard.validate_sql`** parses the SQL with `sqlglot`. It allows exactly **one read
   query** and rejects:
   - writes and DDL anywhere, including inside CTEs, plus `SELECT … INTO` and `FOR UPDATE`;
   - sensitive columns (`staff.password`, `staff.picture`, `film.fulltext`), even through
     `SELECT *`;
   - system catalogs and dangerous functions (`pg_sleep`, file access, `dblink`).

   It adds `LIMIT 200`, or lowers a larger limit. Its error messages are written so the SQL
   agent can fix the query.
2. **The `cinescope_ro` database user** is read-only by default, with no access to the
   sensitive columns.
3. **A statement timeout** of 10 seconds.

**Runs can't loop forever:**
- `MAX_SQL_RETRIES`, `MAX_SUPERVISOR_STEPS`, `MAX_REVISIONS` and the "no repeat" guard;
- LangGraph's `recursion_limit` of 50;
- one run per thread.

**No invented sources.** Citations are checked twice: in the research agent and in the
writer.

**Secrets** stay in `.env` files, which are git-ignored.

---

## 13. Where to look when…

| You want to… | Look in |
|---|---|
| Change how an agent thinks or writes | `backend/app/agents/prompts.py` |
| Change which agent runs next | `agents/supervisor.py` (`decide`, `fallback_route`, `apply_guards`) |
| Add a new agent | Write the node in `agents/`, add it in `graph/builder.py` (node and edges), add it to `RouteDecision.next_agent` (`agents/schemas.py`), `AGENT_DESCRIPTIONS` (`prompts.py`) and `EVENT_AGENT` (`graph/streaming.py`), then add its name and icon on the frontend (`types/api.ts`, `components/agents/AgentStep.tsx`) |
| Allow or block some SQL | `backend/app/db/sql_guard.py` |
| Change limits or the model | `backend/.env` (names in `app/config.py`) |
| Add or change an SSE event | `graph/streaming.py` → `frontend/src/types/api.ts` → `api/stream.ts` (`EVENT_NAMES`) → `store/runReducer.ts` |
| See why a thread's history looks wrong | `backend/app/memory/history.py` |
| Change what the chat shows during a run | `frontend/src/components/chat/LiveTurn.tsx` |
| Change a results tab | `frontend/src/components/results/` |
| Change the approval dialog | `frontend/src/components/approval/`, `hooks/usePlanApproval.ts`, `lib/plan.ts` |
| Change saved preferences | `frontend/src/store/uiStore.ts` (the `partialize` list decides what's saved) |
| Debug a run step by step | Backend logs (each agent logs its decisions), or LangSmith (`backend/README.md`) |
| Run without the UI | `uv run python scripts/run_graph_cli.py "question"` |

---

## 14. Glossary

| Term | Meaning |
|---|---|
| **Agent** | A graph node that calls the LLM for one job (planning, SQL, research, analysis, writing or reviewing) |
| **Guard** | Code that checks or overrides an LLM decision (SQL guard, supervisor guards) |
| **Turn / `turn_id`** | One question and its answer, and the id that tags all its results |
| **Thread / `thread_id`** | One conversation, and the key of its saved state |
| **Checkpoint** | A saved copy of the state after a node ran |
| **Interrupt / resume** | Pausing the graph for your plan decision, and continuing it |
| **Recoverable error** | A problem the run survives (shown in yellow). A non-recoverable one ends the run (shown in red) |
| **Live run** | The run in `runStore` that is streaming now (or just finished), before the history is refetched |
| **Fallback** | The simpler behaviour used when the LLM or a service fails |
