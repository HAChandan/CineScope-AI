import { useMemo, useState } from "react";
import { MessagesSquare } from "lucide-react";
import { useNavigate, useParams } from "react-router";
import { toast } from "sonner";

import { useDeleteThread, useThreads } from "@/api/threads";
import { DeleteThreadDialog } from "@/components/layout/DeleteThreadDialog";
import { ThreadItem } from "@/components/layout/ThreadItem";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { groupThreadsByDate } from "@/lib/threadGroups";
import type { ThreadSummary } from "@/types/api";

interface ThreadListProps {
  onNavigate?: () => void;
}

export function ThreadList({ onNavigate }: ThreadListProps) {
  const { threadId } = useParams();
  const navigate = useNavigate();
  const threads = useThreads();
  const deleteThread = useDeleteThread();
  const [toDelete, setToDelete] = useState<ThreadSummary | null>(null);
  const groups = useMemo(
    () => groupThreadsByDate(threads.data ?? []),
    [threads.data],
  );

  const confirmDelete = () => {
    if (!toDelete) return;
    const { thread_id: id } = toDelete;
    deleteThread.mutate(id, {
      onSuccess: () => {
        setToDelete(null);
        toast.success("Conversation deleted");
        if (id === threadId) navigate("/");
      },
      onError: (error) =>
        toast.error("Couldn't delete the conversation", {
          description: error.message,
        }),
    });
  };

  return (
    <nav aria-label="Recent conversations" className="px-3 py-2">
      {threads.isPending ? (
        <div className="space-y-2 px-2 pt-1" aria-label="Loading conversations">
          {[70, 85, 60, 78].map((w) => (
            <Skeleton key={w} className="h-5" style={{ width: `${w}%` }} />
          ))}
        </div>
      ) : threads.isError ? (
        <div
          role="alert"
          className="space-y-2 rounded-xl border border-dashed px-3 py-4 text-center text-xs text-muted-foreground"
        >
          <p>Couldn't load your conversations.</p>
          <Button
            variant="outline"
            size="xs"
            onClick={() => void threads.refetch()}
          >
            Try again
          </Button>
        </div>
      ) : groups.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
          <MessagesSquare className="size-5" aria-hidden />
          No conversations yet. Ask a question to start one.
        </div>
      ) : (
        groups.map((group) => (
          <section
            key={group.label}
            className="mb-3"
            aria-labelledby={`threads-${group.label}`}
          >
            <h2
              id={`threads-${group.label}`}
              className="px-2 pb-1 text-xs font-medium text-muted-foreground"
            >
              {group.label}
            </h2>
            <ul className="space-y-0.5">
              {group.threads.map((thread) => (
                <ThreadItem
                  key={thread.thread_id}
                  thread={thread}
                  active={thread.thread_id === threadId}
                  onNavigate={onNavigate}
                  onDelete={setToDelete}
                />
              ))}
            </ul>
          </section>
        ))
      )}
      <DeleteThreadDialog
        title={toDelete?.title ?? null}
        pending={deleteThread.isPending}
        onConfirm={confirmDelete}
        onOpenChange={(open) =>
          !open && !deleteThread.isPending && setToDelete(null)
        }
      />
    </nav>
  );
}
