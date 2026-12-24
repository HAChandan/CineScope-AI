import type { RunData } from "@/store/runReducer";
import type { ThreadDetail, Turn } from "@/types/api";

/** The live run in the same shape as a saved turn (for the insights panel). */
export function turnFromRun(run: RunData): Turn {
  return {
    question: run.question,
    plan: run.plan,
    sql_results: run.sqlResults,
    research_findings: run.findings,
    charts: run.charts,
    insights: run.insights,
    // While the writer streams, show the draft; the final report replaces it.
    final_report: run.finalReport || run.draftReport,
    sources: run.sources,
  };
}

/** Saved turns shown before the live one (the live turn replaces its own saved copy). */
export function visibleSavedTurns(
  thread: ThreadDetail | undefined,
  live: RunData | null,
): Turn[] {
  const turns = thread?.turns ?? [];
  return live ? turns.slice(0, live.baseTurnCount) : turns;
}
