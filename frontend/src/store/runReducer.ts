import type {
  AgentKey,
  ChartSpec,
  Finding,
  SQLResult,
  Source,
  StreamEvent,
} from "@/types/api";

// "stopped" is an addition to Section 7: a step that was running when the user pressed Stop.
export type StepStatus = "running" | "ok" | "error" | "stopped";

export interface AgentStepState {
  id: string;
  agent: AgentKey;
  task: string;
  status: StepStatus;
  durationMs?: number;
  startedAt: number;
}

export type RunStatus =
  "idle" | "streaming" | "awaiting_approval" | "done" | "error" | "stopped";

export interface Review {
  approved: boolean;
  issues: string[];
  revision: number;
}

export interface RunData {
  threadId: string | null;
  runId: string | null;
  status: RunStatus;
  question: string;
  /** How many saved turns the thread had before this run (the live turn comes after them). */
  baseTurnCount: number;
  plan: string[];
  steps: AgentStepState[];
  sqlResults: SQLResult[];
  findings: Finding[];
  charts: ChartSpec[];
  insights: string[];
  draftReport: string;
  finalReport: string;
  sources: Source[];
  reviews: Review[];
  pendingApproval: { plan: string[] } | null;
  error: string | null;
}

export const initialRunData: RunData = {
  threadId: null,
  runId: null,
  status: "idle",
  question: "",
  baseTurnCount: 0,
  plan: [],
  steps: [],
  sqlResults: [],
  findings: [],
  charts: [],
  insights: [],
  draftReport: "",
  finalReport: "",
  sources: [],
  reviews: [],
  pendingApproval: null,
  error: null,
};

function finishRunningSteps(
  steps: AgentStepState[],
  status: StepStatus,
): AgentStepState[] {
  return steps.map((s) => (s.status === "running" ? { ...s, status } : s));
}

/** The pure event reducer (Section 7). The store's applyEvent is this plus Date.now(). */
export function reduceRunEvent(
  state: RunData,
  event: StreamEvent,
  now: number,
): RunData {
  switch (event.event) {
    case "run_start":
      return { ...state, runId: event.data.run_id, status: "streaming" };
    case "plan":
      return { ...state, plan: event.data.steps };
    case "interrupt":
      return {
        ...state,
        plan: event.data.plan,
        pendingApproval: { plan: event.data.plan },
        status: "awaiting_approval",
      };
    case "agent_start": {
      const step: AgentStepState = {
        id: `${event.data.agent}-${state.steps.length}`,
        agent: event.data.agent,
        task: event.data.task,
        status: "running",
        startedAt: now,
      };
      const revising =
        event.data.agent === "writer" && state.draftReport !== "";
      return {
        ...state,
        steps: [...state.steps, step],
        draftReport: revising ? "" : state.draftReport,
      };
    }
    case "agent_end": {
      const index = state.steps.findLastIndex(
        (s) => s.agent === event.data.agent && s.status === "running",
      );
      if (index === -1) return state;
      const steps = [...state.steps];
      steps[index] = {
        ...steps[index],
        status: event.data.status,
        durationMs: event.data.duration_ms,
      };
      return { ...state, steps };
    }
    case "sql":
      return { ...state, sqlResults: [...state.sqlResults, event.data] };
    case "research":
      return { ...state, findings: [...state.findings, event.data] };
    case "chart":
      return { ...state, charts: [...state.charts, event.data] };
    case "insights":
      return { ...state, insights: event.data.items };
    case "token":
      return { ...state, draftReport: state.draftReport + event.data.text };
    case "review":
      return { ...state, reviews: [...state.reviews, event.data] };
    case "final":
      return {
        ...state,
        finalReport: event.data.report,
        sources: event.data.sources,
        draftReport: "",
      };
    case "error":
      // A recoverable error (e.g. one failed SQL query) is shown but the run carries on;
      // its step is closed by the agent's own agent_end.
      if (event.data.recoverable)
        return { ...state, error: event.data.message };
      return {
        ...state,
        error: event.data.message,
        status: "error",
        steps: finishRunningSteps(state.steps, "error"),
      };
    case "done":
      return state.status === "streaming"
        ? { ...state, status: "done" }
        : state;
    default: {
      const unhandled: never = event;
      return unhandled;
    }
  }
}

/** The user pressed Stop: the run ends and running steps are marked as stopped. */
export function stopRun(state: RunData): RunData {
  if (state.status !== "streaming") return state;
  return {
    ...state,
    status: "stopped",
    steps: finishRunningSteps(state.steps, "stopped"),
  };
}
