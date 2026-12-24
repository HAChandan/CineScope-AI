import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import { apiFetch } from "@/api/client";
import type { ThreadDetail, ThreadSummary } from "@/types/api";

export const threadKeys = {
  all: ["threads"] as const,
  detail: (threadId: string) => ["threads", threadId] as const,
};

export function useThreads() {
  return useQuery({
    queryKey: threadKeys.all,
    queryFn: ({ signal }) => apiFetch<ThreadSummary[]>("/threads", { signal }),
  });
}

export function useThread(threadId: string | undefined) {
  return useQuery({
    queryKey: threadKeys.detail(threadId ?? ""),
    queryFn: ({ signal }) =>
      apiFetch<ThreadDetail>(`/threads/${encodeURIComponent(threadId ?? "")}`, {
        signal,
      }),
    enabled: Boolean(threadId),
  });
}

const TITLE_CHARS = 60;

/** Same rule as the backend's make_title: first line, at most 60 characters. */
export function titleFromMessage(message: string): string {
  const line = message.trim().split("\n")[0].trim();
  return line.length > TITLE_CHARS
    ? `${line.slice(0, TITLE_CHARS - 1).trimEnd()}…`
    : line;
}

/** Creates a thread and opens it at /t/{id}. */
export function useCreateThread() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return useMutation({
    mutationFn: (title?: string) =>
      apiFetch<ThreadSummary>("/threads", {
        method: "POST",
        body: JSON.stringify(title ? { title } : {}),
      }),
    onSuccess: (thread) => {
      queryClient.setQueryData<ThreadSummary[]>(threadKeys.all, (old) => [
        thread,
        ...(old ?? []).filter((t) => t.thread_id !== thread.thread_id),
      ]);
      queryClient.setQueryData<ThreadDetail>(
        threadKeys.detail(thread.thread_id),
        {
          thread_id: thread.thread_id,
          title: thread.title,
          turns: [],
          pending_interrupt: null,
        },
      );
      void queryClient.invalidateQueries({
        queryKey: threadKeys.all,
        exact: true,
      });
      navigate(`/t/${thread.thread_id}`);
    },
  });
}

/** Deletes a thread. The caller confirms first; on success the list refreshes. */
export function useDeleteThread() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (threadId: string) =>
      apiFetch<{ deleted: boolean }>(
        `/threads/${encodeURIComponent(threadId)}`,
        {
          method: "DELETE",
        },
      ),
    onSuccess: (_result, threadId) => {
      queryClient.setQueryData<ThreadSummary[]>(threadKeys.all, (old) =>
        old?.filter((t) => t.thread_id !== threadId),
      );
      queryClient.removeQueries({ queryKey: threadKeys.detail(threadId) });
      void queryClient.invalidateQueries({
        queryKey: threadKeys.all,
        exact: true,
      });
    },
  });
}
