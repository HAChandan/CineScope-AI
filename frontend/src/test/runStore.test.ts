import { beforeEach, describe, expect, it } from "vitest";

import { parseStreamMessage } from "@/api/stream";
import {
  initialRunData,
  reduceRunEvent,
  stopRun,
  type RunData,
} from "@/store/runReducer";
import { useRunStore } from "@/store/runStore";
import type { StreamEvent } from "@/types/api";

const sql = {
  task: "Revenue by category",
  sql: "SELECT 1",
  columns: ["category", "revenue"],
  rows: [["Sports", 4892.19]],
  row_count: 1,
  summary: "Sports leads.",
  error: null,
};

/** A combined run with one writer revision, as the backend streams it. */
const RECORDED: StreamEvent[] = [
  { event: "run_start", data: { thread_id: "t1", run_id: "r1" } },
  {
    event: "plan",
    data: { steps: ["Get revenue by category", "Check streaming trends"] },
  },
  { event: "agent_start", data: { agent: "supervisor", task: "Routing" } },
  {
    event: "agent_end",
    data: { agent: "supervisor", status: "ok", duration_ms: 800 },
  },
  {
    event: "agent_start",
    data: { agent: "sql_agent", task: "Revenue by category" },
  },
  { event: "sql", data: sql },
  {
    event: "agent_end",
    data: { agent: "sql_agent", status: "ok", duration_ms: 4200 },
  },
  {
    event: "agent_start",
    data: { agent: "research_agent", task: "Streaming trends" },
  },
  {
    event: "research",
    data: {
      task: "Streaming trends",
      summary: "Sports streams well.",
      sources: [{ title: "A", url: "https://a.example" }],
    },
  },
  {
    event: "agent_end",
    data: { agent: "research_agent", status: "ok", duration_ms: 6100 },
  },
  { event: "agent_start", data: { agent: "analyst", task: "Chart it" } },
  {
    event: "chart",
    data: { id: "c1", title: "Revenue", figure: { data: [], layout: {} } },
  },
  { event: "insights", data: { items: ["Sports leads"] } },
  {
    event: "agent_end",
    data: { agent: "analyst", status: "ok", duration_ms: 3000 },
  },
  { event: "agent_start", data: { agent: "writer", task: "Write report" } },
  { event: "token", data: { text: "First " } },
  { event: "token", data: { text: "draft" } },
  {
    event: "agent_end",
    data: { agent: "writer", status: "ok", duration_ms: 2000 },
  },
  { event: "agent_start", data: { agent: "critic", task: "Review" } },
  {
    event: "review",
    data: { approved: false, issues: ["Cite sources"], revision: 1 },
  },
  {
    event: "agent_end",
    data: { agent: "critic", status: "ok", duration_ms: 900 },
  },
  { event: "agent_start", data: { agent: "writer", task: "Revise report" } },
  { event: "token", data: { text: "Second draft" } },
  {
    event: "agent_end",
    data: { agent: "writer", status: "ok", duration_ms: 1500 },
  },
  { event: "agent_start", data: { agent: "critic", task: "Review" } },
  { event: "review", data: { approved: true, issues: [], revision: 2 } },
  {
    event: "agent_end",
    data: { agent: "critic", status: "ok", duration_ms: 700 },
  },
  {
    event: "final",
    data: {
      report: "## Summary\n\nSports leads.",
      sources: [{ title: "A", url: "https://a.example" }],
    },
  },
  { event: "done", data: {} },
];

const start: RunData = {
  ...initialRunData,
  threadId: "t1",
  question: "Q",
  status: "streaming",
};
const play = (events: StreamEvent[], from: RunData = start) =>
  events.reduce((state, e, i) => reduceRunEvent(state, e, 1000 + i), from);

describe("reduceRunEvent", () => {
  it("builds the whole run from a recorded event sequence", () => {
    const state = play(RECORDED);
    expect(state.status).toBe("done");
    expect(state.runId).toBe("r1");
    expect(state.plan).toHaveLength(2);
    expect(state.steps.map((s) => s.agent)).toEqual([
      "supervisor",
      "sql_agent",
      "research_agent",
      "analyst",
      "writer",
      "critic",
      "writer",
      "critic",
    ]);
    expect(state.steps.every((s) => s.status === "ok")).toBe(true);
    expect(state.steps[1].durationMs).toBe(4200);
    expect(state.sqlResults).toEqual([sql]);
    expect(state.findings).toHaveLength(1);
    expect(state.charts).toHaveLength(1);
    expect(state.insights).toEqual(["Sports leads"]);
    expect(state.reviews.map((r) => r.approved)).toEqual([false, true]);
    expect(state.finalReport).toBe("## Summary\n\nSports leads.");
    expect(state.sources).toHaveLength(1);
    expect(state.draftReport).toBe("");
    expect(state.error).toBeNull();
  });

  it("clears the draft when the writer starts a revision", () => {
    const revising = RECORDED.findIndex(
      (e) => e.event === "agent_start" && e.data.task === "Revise report",
    );
    const before = play(RECORDED.slice(0, revising));
    expect(before.draftReport).toBe("First draft");
    const after = play(RECORDED.slice(0, revising + 2));
    expect(after.draftReport).toBe("Second draft");
  });

  it("closes the most recent running step of the agent", () => {
    const state = play([
      { event: "agent_start", data: { agent: "sql_agent", task: "A" } },
      {
        event: "agent_end",
        data: { agent: "sql_agent", status: "ok", duration_ms: 1 },
      },
      { event: "agent_start", data: { agent: "sql_agent", task: "B" } },
      {
        event: "agent_end",
        data: { agent: "sql_agent", status: "error", duration_ms: 2 },
      },
    ]);
    expect(state.steps.map((s) => [s.task, s.status, s.durationMs])).toEqual([
      ["A", "ok", 1],
      ["B", "error", 2],
    ]);
  });

  it("a fatal error then done: status stays error and running steps fail", () => {
    const state = play([
      RECORDED[0],
      { event: "agent_start", data: { agent: "sql_agent", task: "A" } },
      {
        event: "error",
        data: { message: "LLM quota exceeded", recoverable: false },
      },
      { event: "done", data: {} },
    ]);
    expect(state.status).toBe("error");
    expect(state.error).toBe("LLM quota exceeded");
    expect(state.steps[0].status).toBe("error");
  });

  it("a recoverable error keeps the run going", () => {
    const state = play([
      RECORDED[0],
      { event: "agent_start", data: { agent: "sql_agent", task: "A" } },
      {
        event: "error",
        data: { message: "SQL failed", agent: "sql_agent", recoverable: true },
      },
      {
        event: "agent_end",
        data: { agent: "sql_agent", status: "error", duration_ms: 5 },
      },
      { event: "done", data: {} },
    ]);
    expect(state.status).toBe("done");
    expect(state.error).toBe("SQL failed");
  });

  it("an interrupt waits for approval and done keeps it waiting", () => {
    const state = play([
      RECORDED[0],
      { event: "plan", data: { steps: ["One"] } },
      { event: "interrupt", data: { type: "plan_approval", plan: ["One"] } },
      { event: "done", data: {} },
    ]);
    expect(state.status).toBe("awaiting_approval");
    expect(state.pendingApproval).toEqual({ plan: ["One"] });
  });

  it("stopRun marks running steps stopped, and only while streaming", () => {
    const running = play([
      { event: "agent_start", data: { agent: "writer", task: "W" } },
    ]);
    const stopped = stopRun(running);
    expect(stopped.status).toBe("stopped");
    expect(stopped.steps[0].status).toBe("stopped");
    const done = play(RECORDED);
    expect(stopRun(done)).toBe(done);
  });
});

describe("runStore", () => {
  beforeEach(() => useRunStore.getState().reset());

  it("startRun resets the previous run and applyEvent feeds the reducer", () => {
    const store = useRunStore.getState();
    store.startRun("t1", "Old", 0);
    RECORDED.forEach(store.applyEvent);
    store.startRun("t2", "New question", 3);
    const state = useRunStore.getState();
    expect(state).toMatchObject({
      threadId: "t2",
      question: "New question",
      baseTurnCount: 3,
      status: "streaming",
    });
    expect(state.steps).toEqual([]);
  });
});

describe("parseStreamMessage", () => {
  it("parses known events and ignores pings and unknown names", () => {
    expect(parseStreamMessage("token", '{"text":"hi"}')).toEqual({
      event: "token",
      data: { text: "hi" },
    });
    expect(parseStreamMessage("done", "{}")).toEqual({
      event: "done",
      data: {},
    });
    expect(parseStreamMessage("", "")).toBeNull();
    expect(parseStreamMessage("mystery", "{}")).toBeNull();
  });
});
