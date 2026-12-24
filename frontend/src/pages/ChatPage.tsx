import { useEffect, useMemo } from "react";
import { useParams } from "react-router";
import { toast } from "sonner";
import { useShallow } from "zustand/react/shallow";

import { useThread, useThreads } from "@/api/threads";
import { ApprovalBanner } from "@/components/approval/ApprovalBanner";
import { PlanApprovalDialog } from "@/components/approval/PlanApprovalDialog";
import { ChatView } from "@/components/chat/ChatView";
import { AppShell } from "@/components/layout/AppShell";
import {
  InsightsPanel,
  type PanelContent,
} from "@/components/results/InsightsPanel";
import { useChatStream } from "@/hooks/useChatStream";
import { usePlanApproval } from "@/hooks/usePlanApproval";
import { turnFromRun, visibleSavedTurns } from "@/lib/liveTurn";
import { initialRunData, type RunData } from "@/store/runReducer";
import { useRunStore } from "@/store/runStore";
import { useUiStore } from "@/store/uiStore";

const RUN_KEYS = Object.keys(initialRunData) as (keyof RunData)[];

/** `/` (new chat) and `/t/:threadId`. */
export function ChatPage() {
  const { threadId } = useParams();
  const thread = useThread(threadId);
  const threads = useThreads();
  const { send, resume, stop, isCreatingThread } = useChatStream(threadId);
  const selectedTurnIndex = useUiStore((s) => s.selectedTurnIndex);

  // The run's data only (no actions), re-rendering only when a field changes.
  const run = useRunStore(
    useShallow(
      (s) =>
        Object.fromEntries(
          RUN_KEYS.map((k) => [k, s[k]]),
        ) as unknown as RunData,
    ),
  );
  // The live run belongs to this page only if it is for the open thread.
  const live = run.status !== "idle" && run.threadId === threadId ? run : null;
  const streaming = run.status === "streaming";
  const savedTurns = visibleSavedTurns(thread.data, live);
  const approval = usePlanApproval({
    threadId,
    thread: thread.data,
    live,
    resume,
  });

  // A different thread opens with its latest turn selected.
  useEffect(() => {
    useUiStore.getState().selectTurn(null);
  }, [threadId]);

  // While the writer streams, open the Report tab once, unless the user picked a tab this run.
  const draftStarted = live?.status === "streaming" && live.draftReport !== "";
  useEffect(() => {
    if (!draftStarted) return;
    const ui = useUiStore.getState();
    if (!ui.tabPickedByUser && ui.insightsTab !== "report")
      ui.setInsightsTab("report");
  }, [draftStarted]);

  const panel = useMemo<PanelContent | undefined>(() => {
    const selected =
      selectedTurnIndex !== null ? savedTurns[selectedTurnIndex] : undefined;
    if (selected) return { turn: selected };
    if (live) {
      return {
        turn: turnFromRun(live),
        reviews: live.reviews,
        streaming: live.status === "streaming",
      };
    }
    const last = savedTurns.at(-1);
    return last ? { turn: last } : undefined;
  }, [selectedTurnIndex, savedTurns, live]);

  const listTitle = threads.data?.find((t) => t.thread_id === threadId)?.title;
  const title = threadId
    ? (thread.data?.title ?? listTitle ?? "Conversation")
    : "New chat";

  const handleSend = (message: string) => {
    if (streaming) return;
    send(message).catch((error: Error) =>
      toast.error("Couldn't start the conversation", {
        description: error.message,
      }),
    );
  };

  return (
    <AppShell
      title={title}
      chat={
        <ChatView
          thread={thread.data}
          live={live}
          isLoading={Boolean(threadId) && thread.isPending}
          error={thread.error}
          onRetry={() => void thread.refetch()}
          onSend={handleSend}
          onStop={stop}
          streaming={streaming}
          busy={isCreatingThread}
          banner={
            approval.awaiting && !approval.open ? (
              <ApprovalBanner onReview={approval.reopen} />
            ) : null
          }
          inputLockedReason={
            approval.awaiting ? "Approve or reject the plan first…" : undefined
          }
        />
      }
      insights={<InsightsPanel content={panel} />}
    >
      {approval.awaiting && (
        <PlanApprovalDialog
          key={approval.key}
          open={approval.open}
          onMinimize={approval.minimize}
          question={approval.question}
          plan={approval.plan}
          onDecide={approval.decide}
        />
      )}
    </AppShell>
  );
}
