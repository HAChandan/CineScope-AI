import { useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { ApiError, apiFetch } from "@/api/client";
import { resumeChatStream, startChatStream } from "@/api/stream";
import { threadKeys, titleFromMessage, useCreateThread } from "@/api/threads";
import { useRunStore } from "@/store/runStore";
import { useUiStore } from "@/store/uiStore";
import type { ApprovalDecision, StreamEvent, ThreadDetail } from "@/types/api";

// One run at a time for the whole app. Kept outside React so a remount (e.g. the route
// change from "/" to "/t/{id}" right after a thread is created) doesn't lose it.
let activeController: AbortController | null = null;

/**
 * Puts a thread's saved pending plan into the run store as a live turn waiting for approval
 * (after a reload, or a 409 on /chat). Returns false when nothing is pending.
 */
export function restorePendingApproval(thread: ThreadDetail): boolean {
  if (!thread.pending_interrupt) return false;
  const { applyEvent, startRun } = useRunStore.getState();
  const last = thread.turns.at(-1);
  startRun(
    thread.thread_id,
    last?.question ?? "",
    Math.max(thread.turns.length - 1, 0),
  );
  applyEvent({ event: "interrupt", data: thread.pending_interrupt });
  applyEvent({ event: "done", data: {} });
  return true;
}

const failure = (message: string): StreamEvent[] => [
  { event: "error", data: { message, recoverable: false } },
  { event: "done", data: {} },
];

/** send / resume / stop for the chat; every stream event goes to runStore.applyEvent. */
export function useChatStream(threadId: string | undefined) {
  const queryClient = useQueryClient();
  const createThread = useCreateThread();

  const refreshHistory = useCallback(
    (id: string) => {
      void queryClient.invalidateQueries({ queryKey: threadKeys.detail(id) });
      void queryClient.invalidateQueries({
        queryKey: threadKeys.all,
        exact: true,
      });
    },
    [queryClient],
  );

  /** 409 on /chat: either a plan is waiting for approval, or a run is already going. */
  const handleConflict = useCallback(
    async (id: string, error: ApiError) => {
      const { applyEvent } = useRunStore.getState();
      try {
        const thread = await queryClient.fetchQuery({
          queryKey: threadKeys.detail(id),
          queryFn: () =>
            apiFetch<ThreadDetail>(`/threads/${encodeURIComponent(id)}`),
          staleTime: 0,
        });
        if (restorePendingApproval(thread)) return;
      } catch {
        // Fall through and report the original 409.
      }
      failure(error.message).forEach(applyEvent);
    },
    [queryClient],
  );

  const runStream = useCallback(
    async (
      id: string,
      open: (
        onEvent: (e: StreamEvent) => void,
        signal: AbortSignal,
      ) => Promise<void>,
    ) => {
      activeController?.abort();
      const controller = new AbortController();
      activeController = controller;
      const { applyEvent } = useRunStore.getState();
      try {
        await open(applyEvent, controller.signal);
        // The connection closed without `done` (server restarted, network dropped).
        if (
          !controller.signal.aborted &&
          useRunStore.getState().status === "streaming"
        ) {
          failure(
            "The connection to the server was lost before the run finished.",
          ).forEach(applyEvent);
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 409) {
          await handleConflict(id, error);
        } else {
          failure(
            error instanceof Error ? error.message : "Something went wrong.",
          ).forEach(applyEvent);
        }
      } finally {
        if (activeController === controller) activeController = null;
        refreshHistory(id);
      }
    },
    [handleConflict, refreshHistory],
  );

  const send = useCallback(
    async (message: string) => {
      let id = threadId;
      let baseTurnCount = 0;
      if (id) {
        baseTurnCount =
          queryClient.getQueryData<ThreadDetail>(threadKeys.detail(id))?.turns
            .length ?? 0;
      } else {
        try {
          id = (await createThread.mutateAsync(titleFromMessage(message)))
            .thread_id;
        } catch (error) {
          useRunStore.getState().reset();
          throw error;
        }
      }
      const threadIdForRun = id;
      useUiStore.getState().beginRunView();
      useRunStore.getState().startRun(threadIdForRun, message, baseTurnCount);
      const requireApproval = useUiStore.getState().requireApproval;
      await runStream(threadIdForRun, (onEvent, signal) =>
        startChatStream(
          {
            thread_id: threadIdForRun,
            message,
            require_approval: requireApproval,
          },
          onEvent,
          signal,
        ),
      );
    },
    [threadId, queryClient, createThread, runStream],
  );

  /** Continues a run paused for plan approval (used by the approval dialog in F6). */
  const resume = useCallback(
    async (decision: ApprovalDecision, plan?: string[]) => {
      const id = useRunStore.getState().threadId ?? threadId;
      if (!id) return;
      useRunStore
        .getState()
        .continueRun(decision === "edit" ? plan : undefined);
      await runStream(id, (onEvent, signal) =>
        resumeChatStream({ thread_id: id, decision, plan }, onEvent, signal),
      );
    },
    [threadId, runStream],
  );

  const stop = useCallback(() => {
    activeController?.abort();
    activeController = null;
    useRunStore.getState().markStopped();
  }, []);

  return { send, resume, stop, isCreatingThread: createThread.isPending };
}
