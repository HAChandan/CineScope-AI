# How CineScope AI works: a plain-language guide

This guide explains **what CineScope AI does and how it works**, without code. If you've never
opened the source files, start here.

For the code-level explanation, see [`FUNCTIONALITY.md`](FUNCTIONALITY.md). For diagrams, see
[`FLOWCHARTS.md`](FLOWCHARTS.md).

---

## 1. What is CineScope AI?

Imagine you own a **DVD rental business**. You have years of records: films, customers, rentals,
payments and two stores. You'd like answers to questions like:

- *"Which film categories earn the most money?"*
- *"Which store is doing better?"*
- *"Are the genres we earn most from also popular on streaming today?"*

Normally you'd need someone who can write database queries, someone to search the internet,
someone to make charts and someone to write the summary.

**CineScope AI is that team, made of AI assistants.** You type a question in plain English. The
AI team plans the work, looks up your data, searches the web if needed, makes charts and writes
a short report with sources. You watch each step happen on screen.

---

## 2. The team: who does what

Think of it as a small office. Each team member is an AI "agent" with one job.

| Team member | Job | Real-world comparison |
|---|---|---|
| 🧭 **Planner** | Reads your question and writes a short plan (2–6 steps) | A manager who breaks a task into steps |
| 🎯 **Supervisor** | Decides who works next, and on what | A team lead handing out tasks |
| 🗄️ **SQL Agent** | Looks up the answer in your business database | A data clerk who pulls numbers from the records |
| 🌐 **Research Agent** | Searches the internet for market information | A researcher who reads articles and notes the sources |
| 📊 **Analyst** | Finds the key insights and makes charts | A data analyst preparing slides |
| ✍️ **Writer** | Writes the final report | A report writer |
| 🔍 **Critic** | Checks the report for mistakes before you see it | An editor who checks the facts |

**Not every question needs everyone.**
- "How many films do we have?" only needs the SQL Agent and the Writer.
- "What are streaming trends?" only needs the Research Agent and the Writer.
- A mixed question uses most of the team.

The Planner and Supervisor decide this for each question.

---

## 3. What happens when you ask a question

Here is the whole journey in simple steps.

```mermaid
flowchart TD
    A["1. You ask a question"] --> B["2. Planner writes a plan"]
    B --> C{"3. Plan approval on?"}
    C -- "yes" --> D["You approve, edit or reject the plan"]
    C -- "no" --> E
    D -- "approve / edit" --> E["4. Supervisor hands out the work"]
    D -- "reject" --> X["Cancelled"]
    E --> F["5. Agents do their jobs<br/>database · web · charts"]
    F --> E
    E -- "enough information" --> G["6. Writer writes the report"]
    G --> H{"7. Critic checks it"}
    H -- "needs fixing" --> G
    H -- "looks good" --> I["8. You see the answer,<br/>report, data, charts and sources"]
```

**Step 1: You ask.** You type a question and press Enter, or click one of the suggested
questions.

**Step 2: The Planner makes a plan.** For example:
1. Find total revenue for each film category in the database.
2. Research current streaming trends for those genres.
3. Compare the two and make a chart.
4. Write the report.

The plan appears on your screen.

**Step 3: You approve the plan (optional).** If you turned on *Plan approval* in the sidebar,
the AI stops and shows you the plan. You can:
- **Approve** it as it is.
- **Edit** it: change, reorder, delete or add steps. The AI then follows *your* plan. If you
  delete the web research step, no web research is done.
- **Reject** it: nothing more happens, and the question shows *"Cancelled by you"*.

If plan approval is off, this step is skipped.

**Step 4: The Supervisor hands out the work.** It looks at the plan and at what has been done
so far, and picks the next team member. It goes round this loop (pick an agent, the agent
works, report back) until there is enough information for the report.

**Step 5: The agents do their jobs.**
- The **SQL Agent** writes a database query, checks it's safe, runs it and summarizes the
  numbers. If the query has an error, it reads the error and **fixes its own query**, up to 3
  times.
- The **Research Agent** runs a few web searches, reads the results and writes a short summary.
  Each fact cites its source as [1], [2] and so on.
- The **Analyst** finds 3–5 key insights in the numbers and turns them into charts.

**Step 6: The Writer writes the report.** It combines everything into a short report: a summary,
the key numbers, market context and recommendations, plus a list of sources. You see it being
typed out live, word by word.

**Step 7: The Critic checks the report.** It checks that:
- the report answers your question;
- the numbers match the database;
- every outside fact has a source;
- nothing is made up.

If something is wrong, it sends the report back to the Writer with notes. This happens at most
twice, so it never goes on forever.

**Step 8: You get the answer.**
- In the chat you see a **short answer**: the first paragraph.
- On the right you see the full **results**: the report, the data tables, the charts and the
  sources.

A typical question takes **about 15 to 60 seconds**, depending on how much work it needs.

The table in Section 8 shows which team members usually work on each type of question. The
exact team can vary: the Supervisor decides as it goes.

---

## 4. What you see on screen

The screen has three parts:

```
┌──────────────┬──────────────────────────────┬──────────────────────────┐
│   SIDEBAR    │            CHAT              │         RESULTS          │
│              │                              │                          │
│ + New chat   │  Your question               │ [Report][Data][Charts]   │
│              │                              │ [Sources]                │
│ Today        │  📋 Plan                      │                          │
│  · Question1 │  ⏱ Agent progress            │  The full report,        │
│  · Question2 │     ✓ SQL Agent  2.1s        │  tables, charts and      │
│ Yesterday    │     ✓ Writer     5.3s        │  sources for the         │
│  · …         │                              │  selected answer         │
│              │  Short answer …              │                          │
│ Plan approval│  [View report]               │                          │
│ Theme        │  [Ask something…      ] [➤]  │                          │
└──────────────┴──────────────────────────────┴──────────────────────────┘
```

### The sidebar (left)
- **New chat** starts a fresh conversation.
- Your **past conversations**, grouped by *Today*, *Yesterday*, *Previous 7 days* and *Older*.
  Click one to open it, or delete it.
- The **Plan approval** switch: when it's on, you review each plan before the AI starts.
- **Theme**: light, dark, or the same as your computer.

### The chat (middle)
- Your question, then the **plan** and a **live progress list**. Each team member appears as
  it starts, with a spinner, then a tick (✓) and the time it took.
- *"Writing report…"* while the Writer works.
- The **short answer**, with counts like *"1 query · 1 chart · 5 sources"* and a **View
  report** button.
- Under the latest answer, **follow-up suggestions**: *Break down by store*, *Show monthly
  trend*, *Compare with market trends*.
- Next to each question, **Copy** and **Ask again**.
- A **Stop** button while the AI is working.

### The results panel (right): four tabs

| Tab | What's in it | What you can do |
|---|---|---|
| **Report** | The full written report. Numbers like [1] are links to the sources | Copy it, or download it as a Markdown file |
| **Data** | Every database query the AI ran: what it was for, the SQL, and the result table | Show all rows, export to CSV (opens in Excel) |
| **Charts** | Interactive charts and the key insights | Hover for values, zoom, save as an image |
| **Sources** | The web research summaries and the list of websites used | Open any source |

Clicking an **older answer** in the chat shows *its* results in this panel.

### The header (top)
- The **conversation title**.
- A **status dot**: 🟢 everything is working, 🟠 the database can't be reached, 🔴 the server
  is off.
- A **database button** that lists all the tables and columns in the business data, so you know
  what you can ask about.
- On a phone: a **Chat / Results** switch, because the screen is too narrow for both.

---

## 5. Conversations and memory

**The AI remembers the conversation.** If you ask *"What's the revenue per store?"* and then
*"Now break it down by month"*, it knows "it" means store revenue. It keeps the **last 3
questions and answers** in mind.

**Everything is saved.**
- Close the browser and come back later: your conversations are still in the sidebar.
- A plan waiting for your approval is saved too. Even after a page reload or a server
  restart, the approval dialog comes back.

**Each conversation is separate.** A new chat starts with no memory of other chats.

---

## 6. How it keeps your data safe

The AI writes its own database queries, so CineScope AI has **three safety layers** to make
sure it can only *read* data and never change it:

1. **A safety checker.** Before any query runs, a checker reads it and only allows a single
   "look up" (read) query. Anything that could change or delete data is blocked. So are
   private fields such as staff passwords. Results are also limited to 200 rows.
2. **A read-only database account.** The AI connects with an account that has no permission to
   change anything, even if a query somehow got past the checker.
3. **A time limit.** A query that takes longer than 10 seconds is stopped.

**The answers are grounded.**
- Web sources are checked: a citation that doesn't match a real search result is removed.
- The Critic checks the report's numbers against the database results.
- The AI can't loop forever: there are limits on query retries, steps and report rewrites.

**Your keys are private.** API keys and passwords live only in local `.env` files, which are
never shared or uploaded.

---

## 7. When something goes wrong

| What happens | What you see | What to do |
|---|---|---|
| One database query fails | A small yellow note. The AI tries to fix the query and carries on | Nothing: usually it recovers by itself |
| The whole run fails | A red box with a **Retry** button | Click Retry |
| You click **Stop** | *"Stopped. Ask again when you're ready."* | Ask again whenever you like |
| The server is off | A red status dot and a friendly error message | Start the backend (see the README) |
| The AI service's daily limit is used up | Answers become slow or seem stuck | Wait for the daily reset, or switch the AI model in the settings |

---

## 8. Example questions to try

| Type | Example | Who works on it |
|---|---|---|
| Database only | *How many films are in each category?* | SQL Agent → (Analyst) → Writer → Critic |
| Database only | *What is the total revenue per store?* | SQL Agent → Writer → Critic |
| Web only | *What are the current trends in the streaming industry?* | Research Agent → Writer → Critic |
| Combined | *Which film categories earn the most revenue, and are those genres trending in streaming today?* | SQL Agent → Research Agent → (Analyst, when a chart helps) → Writer → Critic |
| Follow-up | *Break down by store* / *Show monthly trend* | Depends on the question |

---

## 9. The building blocks, in one sentence each

| Part | What it is |
|---|---|
| **Frontend** | The website you see and click: chat, sidebar and results |
| **Backend** | The server program where the AI team works |
| **AI model** | The language model the agents "think" with (Google Gemini by default; others can be switched in) |
| **Business database** | The DVD rental data: films, customers, rentals, payments, stores |
| **App database** | Where conversations and paused plans are saved |
| **Web search** | Tavily, with DuckDuckGo as a backup, for internet research |
| **Live updates** | The server sends progress to the website step by step, so you can watch the work happen |

---

## 10. In short

> You ask a business question → a **Planner** plans it → (you can approve the plan) → a
> **Supervisor** sends the work to the right agents, who **query the database**, **search the
> web** and **make charts** → a **Writer** writes a cited report → a **Critic** checks it →
> you see the answer, the data, the charts and the sources, all live and saved for later.
