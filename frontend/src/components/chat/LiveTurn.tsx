import { CircleSlash, Loader2, PenLine, TriangleAlert } from "lucide-react";

import { AgentTimeline } from "@/components/agents/AgentTimeline";
import { PlanCard } from "@/components/agents/PlanCard";
import { CancelledNote } from "@/components/chat/CancelledNote";
import { ShortAnswer } from "@/components/chat/ShortAnswer";
import { TurnAvatar } from "@/components/chat/TurnAvatar";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { isCancelledReport } from "@/lib/plan";
import type { RunData } from "@/store/runStore";

interface LiveTurnProps {
  run: RunData;
  /** Resends the question after a failed run; omitted while asking isn't possible. */
  onRetry?: (question: string) => void;
}

function Note({
  icon: Icon,
  children,
  spin = false,
}: {
  icon: typeof Loader2;
  children: string;
  spin?: boolean;
}) {
  return (
    <p className="flex items-center gap-2 text-xs text-muted-foreground">
      <Icon
        className={spin ? "size-3.5 animate-spin" : "size-3.5"}
        aria-hidden
      />
      {children}
    </p>
  );
}

/** The turn being run now: plan, agent timeline, progress and the answer when it's done. */
export function LiveTurn({ run, onRetry }: LiveTurnProps) {
  const streaming = run.status === "streaming";
  const writerRunning = run.steps.some(
    (s) => s.agent === "writer" && s.status === "running",
  );
  const writing =
    streaming && (writerRunning || run.draftReport !== "") && !run.finalReport;
  const starting = streaming && run.plan.length === 0 && run.steps.length === 0;
  const cancelled = isCancelledReport(run.finalReport);
  const revision = run.reviews.filter((r) => !r.approved).length;

  return (
    <div className="flex gap-3">
      <TurnAvatar />
      <div className="min-w-0 flex-1 space-y-3">
        {starting && (
          <Note icon={Loader2} spin>
            Planning…
          </Note>
        )}
        {run.plan.length > 0 && (
          <PlanCard
            muted={cancelled}
            steps={run.plan}
            awaitingApproval={run.status === "awaiting_approval"}
          />
        )}
        {run.steps.length > 0 && <AgentTimeline steps={run.steps} />}
        {writing && (
          <Note icon={PenLine}>
            {revision > 0
              ? `Revising the report (round ${revision + 1})…`
              : "Writing report…"}
          </Note>
        )}
        {run.error && run.status !== "error" && (
          <p className="flex items-start gap-2 rounded-lg bg-amber-500/10 px-2.5 py-1.5 text-xs text-amber-800 dark:text-amber-300">
            <TriangleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            {run.error}
          </p>
        )}
        {run.status === "error" && (
          <ErrorBanner
            title="The run failed"
            message={run.error ?? "Something went wrong."}
            action={
              onRetry && run.question ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => onRetry(run.question)}
                >
                  Retry
                </Button>
              ) : undefined
            }
          />
        )}
        {run.status === "stopped" && (
          <Note icon={CircleSlash}>Stopped. Ask again when you're ready.</Note>
        )}
        {cancelled && <CancelledNote />}
        {run.finalReport && !cancelled && (
          <ShortAnswer
            report={run.finalReport}
            queries={run.sqlResults.length}
            charts={run.charts.length}
            sources={run.sources.length}
            turnIndex={null}
          />
        )}
      </div>
    </div>
  );
}
