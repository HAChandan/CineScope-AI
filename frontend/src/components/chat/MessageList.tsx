import { Link } from "react-router";

import { ApiError } from "@/api/client";
import { AssistantTurn } from "@/components/chat/AssistantTurn";
import { EmptyState } from "@/components/chat/EmptyState";
import { FollowUpChips } from "@/components/chat/FollowUpChips";
import { LiveTurn } from "@/components/chat/LiveTurn";
import { UserMessage } from "@/components/chat/UserMessage";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { visibleSavedTurns } from "@/lib/liveTurn";
import { isCancelledReport } from "@/lib/plan";
import type { RunData } from "@/store/runStore";
import type { ThreadDetail } from "@/types/api";

interface MessageListProps {
  thread: ThreadDetail | undefined;
  /** The run for this thread, if there is one; shown after the saved turns before it. */
  live: RunData | null;
  isLoading: boolean;
  error: Error | null;
  onRetry: () => void;
  onAsk: (question: string) => void;
  busy?: boolean;
}

export function MessageList({
  thread,
  live,
  isLoading,
  error,
  onRetry,
  onAsk,
  busy,
}: MessageListProps) {
  if (isLoading && !live) {
    return (
      <div
        className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6"
        aria-label="Loading conversation"
      >
        <Skeleton className="ml-auto h-9 w-2/3 rounded-2xl" />
        <Skeleton className="h-20 w-full rounded-xl" />
      </div>
    );
  }

  if (error && !live) {
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <div className="mx-auto w-full max-w-3xl px-4 py-6">
        <ErrorBanner
          title={
            notFound
              ? "Conversation not found"
              : "Couldn't load this conversation"
          }
          message={notFound ? "It may have been deleted." : error.message}
          action={
            notFound ? (
              <Button variant="outline" size="sm" asChild>
                <Link to="/">Start a new chat</Link>
              </Button>
            ) : (
              <Button variant="outline" size="sm" onClick={onRetry}>
                Try again
              </Button>
            )
          }
        />
      </div>
    );
  }

  const allTurns = thread?.turns ?? [];
  // The live turn replaces its own saved copy once history is refreshed: no duplicates.
  const turns = visibleSavedTurns(thread, live);
  if (turns.length === 0 && !live)
    return <EmptyState onAsk={onAsk} disabled={busy} />;

  // Follow-up suggestions go after the latest answer, once nothing is running or waiting.
  const lastReport = live
    ? live.status === "done"
      ? live.finalReport
      : ""
    : thread?.pending_interrupt
      ? ""
      : (turns.at(-1)?.final_report ?? "");
  const showFollowUps = lastReport !== "" && !isCancelledReport(lastReport);

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6">
      <ol className="space-y-6" aria-label="Conversation">
        {turns.map((turn, index) => (
          <li key={index} className="space-y-4">
            <UserMessage
              text={turn.question}
              onAskAgain={onAsk}
              disabled={busy}
            />
            <AssistantTurn
              index={index}
              turn={turn}
              awaitingApproval={
                index === allTurns.length - 1 &&
                thread?.pending_interrupt != null
              }
            />
          </li>
        ))}
        {live && (
          <li className="space-y-4">
            {live.question && (
              <UserMessage
                text={live.question}
                onAskAgain={onAsk}
                disabled={busy}
              />
            )}
            <LiveTurn run={live} onRetry={busy ? undefined : onAsk} />
          </li>
        )}
      </ol>
      {showFollowUps && (
        <div className="mt-4">
          <FollowUpChips onAsk={onAsk} disabled={busy} />
        </div>
      )}
    </div>
  );
}
