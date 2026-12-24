import { MoreHorizontal, Trash2 } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import type { ThreadSummary } from "@/types/api";

interface ThreadItemProps {
  thread: ThreadSummary;
  active: boolean;
  onNavigate?: () => void;
  onDelete: (thread: ThreadSummary) => void;
}

export function ThreadItem({
  thread,
  active,
  onNavigate,
  onDelete,
}: ThreadItemProps) {
  return (
    <li
      className={cn(
        "group/thread relative flex items-center rounded-lg text-sm hover:bg-sidebar-accent",
        active &&
          "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
      )}
    >
      <Link
        to={`/t/${thread.thread_id}`}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        title={thread.title}
        className="min-w-0 flex-1 truncate rounded-lg py-1.5 pr-8 pl-2 outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
      >
        {thread.title}
      </Link>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon-xs"
            aria-label={`Options for ${thread.title}`}
            className="absolute right-1 opacity-0 group-hover/thread:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100 pointer-coarse:opacity-100"
          >
            <MoreHorizontal aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" side="right">
          <DropdownMenuItem
            variant="destructive"
            onSelect={() => onDelete(thread)}
          >
            <Trash2 aria-hidden />
            Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </li>
  );
}
