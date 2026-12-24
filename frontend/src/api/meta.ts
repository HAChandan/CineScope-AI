import { useQuery } from "@tanstack/react-query";

import { apiFetch } from "@/api/client";
import type { HealthStatus, TableSchema } from "@/types/api";

export const HEALTH_POLL_MS = 30_000;

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => apiFetch<HealthStatus>("/health", { signal }),
    refetchInterval: HEALTH_POLL_MS,
    refetchIntervalInBackground: false,
    retry: false,
    staleTime: 0,
  });
}

export function useSuggestedQuestions() {
  return useQuery({
    queryKey: ["suggested-questions"],
    queryFn: ({ signal }) =>
      apiFetch<string[]>("/suggested-questions", { signal }),
    staleTime: Infinity,
  });
}

export function useSchema() {
  return useQuery({
    queryKey: ["schema"],
    queryFn: ({ signal }) => apiFetch<TableSchema[]>("/schema", { signal }),
    staleTime: Infinity,
  });
}
