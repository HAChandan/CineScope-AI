import { create } from "zustand";

import {
  initialRunData,
  reduceRunEvent,
  stopRun,
  type RunData,
} from "@/store/runReducer";
import type { StreamEvent } from "@/types/api";

export type {
  AgentStepState,
  Review,
  RunData,
  RunStatus,
  StepStatus,
} from "@/store/runReducer";

interface RunActions {
  /** Starts a fresh live turn. `baseTurnCount`: saved turns that come before it. */
  startRun: (
    threadId: string,
    question: string,
    baseTurnCount?: number,
  ) => void;
  /** The ONLY way stream data enters the store. */
  applyEvent: (event: StreamEvent) => void;
  /** A paused run continues (after plan approval): the stream is about to reopen. */
  continueRun: (editedPlan?: string[]) => void;
  markStopped: () => void;
  reset: () => void;
}

export type RunState = RunData & RunActions;

export const useRunStore = create<RunState>()((set) => ({
  ...initialRunData,
  startRun: (threadId, question, baseTurnCount = 0) =>
    set({
      ...initialRunData,
      threadId,
      question,
      baseTurnCount,
      status: "streaming",
    }),
  applyEvent: (event) =>
    set((state) => reduceRunEvent(state, event, Date.now())),
  continueRun: (editedPlan) =>
    set((state) => ({
      status: "streaming",
      pendingApproval: null,
      error: null,
      plan: editedPlan ?? state.plan,
    })),
  markStopped: () => set((state) => stopRun(state)),
  reset: () => set(initialRunData),
}));

/** True while a stream is open (the input is locked and Stop is shown). */
export const selectIsStreaming = (state: RunState) =>
  state.status === "streaming";
