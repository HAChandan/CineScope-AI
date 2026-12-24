import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { restorePendingApproval } from "@/hooks/useChatStream";
import { useRunStore, type RunData } from "@/store/runStore";
import type { ApprovalDecision, ThreadDetail } from "@/types/api";

interface PlanApprovalOptions {
  threadId: string | undefined;
  thread: ThreadDetail | undefined;
  /** The live run for the open thread, if any. */
  live: RunData | null;
  resume: (decision: ApprovalDecision, plan?: string[]) => Promise<void>;
}

/**
 * The plan-approval state for the open thread: restores a pending plan from history
 * (e.g. after a reload), and tracks whether the dialog is open or minimized to a banner.
 */
export function usePlanApproval({
  threadId,
  thread,
  live,
  resume,
}: PlanApprovalOptions) {
  const awaiting =
    live?.status === "awaiting_approval" && live.pendingApproval !== null;
  const plan = awaiting ? (live?.pendingApproval?.plan ?? []) : [];
  const key = awaiting
    ? `${live?.threadId}|${live?.question}|${plan.join("\n")}`
    : null;
  const [minimizedKey, setMinimizedKey] = useState<string | null>(null);

  // Re-opening a thread that waits for approval (or reloading it) brings the plan back.
  // Skipped while another thread's run is streaming: the run store holds one run at a time.
  const pending =
    thread?.pending_interrupt != null && thread.thread_id === threadId;
  const hasLiveRun = live !== null;
  useEffect(() => {
    if (!pending || hasLiveRun || !thread) return;
    if (useRunStore.getState().status === "streaming") return;
    restorePendingApproval(thread);
  }, [pending, hasLiveRun, thread]);

  const decide = useCallback(
    (decision: ApprovalDecision, editedPlan?: string[]) => {
      resume(decision, editedPlan).catch((error: Error) =>
        toast.error("Couldn't send your decision", {
          description: error.message,
        }),
      );
    },
    [resume],
  );

  return {
    awaiting,
    key,
    question: live?.question ?? "",
    plan,
    open: awaiting && minimizedKey !== key,
    minimize: () => setMinimizedKey(key),
    reopen: () => setMinimizedKey(null),
    decide,
  };
}
