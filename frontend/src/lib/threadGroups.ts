import { differenceInCalendarDays } from "date-fns";

import type { ThreadSummary } from "@/types/api";

export type ThreadGroupLabel =
  "Today" | "Yesterday" | "Previous 7 days" | "Older";

export interface ThreadGroup {
  label: ThreadGroupLabel;
  threads: ThreadSummary[];
}

const ORDER: ThreadGroupLabel[] = [
  "Today",
  "Yesterday",
  "Previous 7 days",
  "Older",
];

function groupFor(date: Date, now: Date): ThreadGroupLabel {
  const days = differenceInCalendarDays(now, date);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days <= 7) return "Previous 7 days";
  return "Older";
}

/** Newest first, grouped by when the thread was last used. Empty groups are left out. */
export function groupThreadsByDate(
  threads: ThreadSummary[],
  now = new Date(),
): ThreadGroup[] {
  const sorted = [...threads].sort(
    (a, b) =>
      new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime(),
  );
  const groups = new Map<ThreadGroupLabel, ThreadSummary[]>();
  for (const thread of sorted) {
    const label = groupFor(new Date(thread.updated_at), now);
    groups.set(label, [...(groups.get(label) ?? []), thread]);
  }
  return ORDER.filter((label) => groups.has(label)).map((label) => ({
    label,
    threads: groups.get(label) ?? [],
  }));
}
