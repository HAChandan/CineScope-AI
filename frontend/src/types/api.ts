// Types of the API & SSE contract. Must match docs/FRONTEND_PLAN.md Section 6
// (and docs/BACKEND_PLAN.md Section 9). Change both plans before changing this file.

export type AgentKey =
  | "supervisor" | "sql_agent" | "research_agent" | "analyst" | "writer" | "critic";

export interface ThreadSummary { thread_id: string; title: string; created_at: string; updated_at: string; }

export interface SQLResult {
  task: string; sql: string; columns: string[]; rows: unknown[][];
  row_count: number; summary: string; error: string | null;
}
export interface Source { title: string; url: string; }
export interface Finding { task: string; summary: string; sources: Source[]; }
export interface ChartSpec { id: string; title: string; figure: { data: unknown[]; layout: Record<string, unknown> }; }

export interface Turn {
  question: string;
  plan: string[];
  sql_results: SQLResult[];
  research_findings: Finding[];
  charts: ChartSpec[];
  insights: string[];
  final_report: string;
  sources: Source[];
}
export interface ThreadDetail {
  thread_id: string; title: string; turns: Turn[];
  pending_interrupt: { type: "plan_approval"; plan: string[] } | null;
}
export interface HealthStatus { status: "ok" | "degraded"; db: boolean; llm_provider: string; }
export interface TableSchema { table: string; columns: { name: string; type: string }[]; }

export type ApprovalDecision = "approve" | "edit" | "reject";

// ---- SSE events (discriminated union on `event`) ----
export type StreamEvent =
  | { event: "run_start";   data: { thread_id: string; run_id: string } }
  | { event: "plan";        data: { steps: string[] } }
  | { event: "interrupt";   data: { type: "plan_approval"; plan: string[] } }
  | { event: "agent_start"; data: { agent: AgentKey; task: string } }
  | { event: "agent_end";   data: { agent: AgentKey; status: "ok" | "error"; duration_ms: number } }
  | { event: "sql";         data: SQLResult }
  | { event: "research";    data: Finding }
  | { event: "chart";       data: ChartSpec }
  | { event: "insights";    data: { items: string[] } }
  | { event: "token";       data: { text: string } }
  | { event: "review";      data: { approved: boolean; issues: string[]; revision: number } }
  | { event: "final";       data: { report: string; sources: Source[] } }
  | { event: "error";       data: { message: string; agent?: AgentKey; recoverable: boolean } }
  | { event: "done";        data: Record<string, never> };
