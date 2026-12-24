# CineScope AI — frontend

The web app for CineScope AI, a multi-agent business analyst over the `dvdrental` database.
You ask a question; a planner, SQL, research and analyst agents work on it; you watch them
live and read the report, tables, charts and sources.

Built with Vite, React 19, TypeScript (strict), Tailwind CSS v4 and shadcn/ui.
The plan and the decisions behind it are in [`docs/FRONTEND_PLAN.md`](../docs/FRONTEND_PLAN.md).

## Setup

Needs Node 20+ and the backend running (see `backend/`, by default on port 8000).

```powershell
cd frontend
npm.cmd install
copy .env.example .env   # optional: only if the API isn't at http://localhost:8000
npm.cmd run dev          # http://localhost:5173
```

On Windows, `npm.cmd` avoids the PowerShell error "running scripts is disabled". Or allow
local scripts once with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

| Variable       | Default                 | Meaning                    |
| -------------- | ----------------------- | -------------------------- |
| `VITE_API_URL` | `http://localhost:8000` | Where the FastAPI app runs |

## Scripts

| Script                 | What it does                                                             |
| ---------------------- | ------------------------------------------------------------------------ |
| `npm run dev`          | Dev server with hot reload on port 5173                                  |
| `npm run build`        | Type-check (`tsc -b`) and build into `dist/`                             |
| `npm run preview`      | Serve the built `dist/`                                                  |
| `npm run lint`         | oxlint                                                                   |
| `npm run format`       | Prettier, write                                                          |
| `npm run format:check` | Prettier, check only                                                     |
| `npm test`             | Vitest + Testing Library (jsdom), watch mode; `npx vitest run` runs once |

## Using it

- **Ask** in the input, or pick a suggested question. Enter sends, Shift+Enter adds a line,
  2000 characters at most.
- **Watch** the plan and each agent step live. **Stop** cancels the run.
- **Read** the results on the right (on narrow screens, the header's _Results_ switch):
  Report, Data (SQL and tables, CSV export), Charts and Sources. Click an older answer, or its
  _View report_, to show its results.
- **Plan approval** (sidebar switch): the run pauses on the plan; approve, edit the steps, or
  reject. Closing the dialog keeps the plan waiting behind a _Review_ banner, also after a reload.
- **Follow up** with the chips under the latest answer, or _Ask again_ / copy on any question.
- **Database schema**: the header's database button lists every table and column.

Keyboard: **Ctrl+K** (⌘K) focuses the input, **Ctrl+Shift+O** (⌘⇧O) starts a new chat.

## Architecture

```
src/
  api/          fetch client, TanStack Query hooks (threads, health, schema), SSE stream
  store/        Zustand: uiStore (persisted prefs + view state), runStore + runReducer (live run)
  hooks/        useChatStream (send/resume/stop), usePlanApproval, useAutoScroll, useShortcuts, useTheme
  components/
    layout/     AppShell, Header, Sidebar, thread list, schema explorer
    chat/       message list, live turn, saved turns, input, empty state, follow-ups
    agents/     plan card and agent timeline
    approval/   plan approval dialog, step editor, banner
    results/    insights panel and its Report / Data / Charts / Sources views
    common/     error boundary, error banner, copy button, code block
  lib/          pure helpers (formatting, citations, CSV, plan, motion, shortcuts)
  pages/        ChatPage (the only page: `/` and `/t/:threadId`)
```

**Server state vs run state.** Saved conversations come from the API through TanStack Query
(`useThreads`, `useThread`). The run in progress lives in `runStore`; it is never mixed into
the query cache.

**The stream flow.**

1. `useChatStream.send()` creates the thread if needed and resets the view.
2. It POSTs `/api/chat` with `fetch-event-source`.
3. Every SSE event (`plan`, `agent_start`, `sql`, `token`, `final`, …) goes through
   `reduceRunEvent`, a pure, tested reducer, into `runStore`.
4. Components read only the fields they need.
5. On `done`, the thread is refetched. The saved turn then replaces the live one, without a
   duplicate (`lib/liveTurn.ts`).

**Plan approval.** An `interrupt` event sets the run to `awaiting_approval`.
`usePlanApproval` opens the dialog, and the decision goes to `/api/chat/resume`, which streams
the rest of the same turn. A thread that is still waiting when it's opened (for example after
a reload) is restored from its `pending_interrupt`.

**Errors.**

- Recoverable agent errors show as a note in the turn.
- A failed run shows a banner with _Retry_.
- Failed mutations show a toast.
- A render crash is caught by the error boundary.

## Quality

- **Tests:** Vitest covers the reducer, stores, helpers and the main components (`src/test/`).
- **Accessibility:**
  - Every icon button has a label.
  - Focus rings are visible.
  - The agent timeline is a polite live region.
  - "Reduce motion" turns animations and smooth scrolling off.
- **Bundle:** Plotly (about 4.6 MB) and the Data / Sources tabs load on first use. Vendor
  code is split into `react`, `radix` and `markdown` chunks.

## Screenshots

Add screenshots to `docs/screenshots/` and link them here: the empty state, a finished
answer with its report, the plan approval dialog, and the mobile view.
