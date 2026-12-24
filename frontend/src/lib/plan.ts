/** The backend's report for a rejected plan (CANCELLED_REPORT in app/agents/state.py). */
export const CANCELLED_REPORT = "Request cancelled by user.";

/** The backend accepts at most 10 steps for an edited plan. */
export const MAX_PLAN_STEPS = 10;
export const MAX_STEP_CHARS = 300;

export function isCancelledReport(report: string): boolean {
  return report.trim() === CANCELLED_REPORT;
}

/** Trimmed, non-empty steps (what is sent as an edited plan). */
export function cleanSteps(steps: string[]): string[] {
  return steps.map((s) => s.trim()).filter(Boolean);
}

/** True when the edited plan differs from the original (ignoring blank steps and spacing). */
export function planChanged(original: string[], edited: string[]): boolean {
  const a = cleanSteps(original);
  const b = cleanSteps(edited);
  return a.length !== b.length || a.some((step, i) => step !== b[i]);
}
