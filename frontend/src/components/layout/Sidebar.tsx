import { useId } from "react";
import { Clapperboard, Loader2, Plus } from "lucide-react";
import { toast } from "sonner";

import { useCreateThread } from "@/api/threads";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { ThreadList } from "@/components/layout/ThreadList";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Switch } from "@/components/ui/switch";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { SHORTCUTS } from "@/lib/shortcuts";
import { useUiStore } from "@/store/uiStore";

interface SidebarProps {
  /** Called after a navigation (the mobile sheet closes itself with it). */
  onNavigate?: () => void;
}

export function Sidebar({ onNavigate }: SidebarProps) {
  const createThread = useCreateThread();
  const requireApproval = useUiStore((s) => s.requireApproval);
  const setRequireApproval = useUiStore((s) => s.setRequireApproval);
  const approvalId = useId();

  const startNewChat = () => {
    createThread.mutate(undefined, {
      onSuccess: () => onNavigate?.(),
      onError: (error) =>
        toast.error("Couldn't start a new chat", {
          description: error.message,
        }),
    });
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-12 shrink-0 items-center gap-2 px-4">
        <span className="flex size-7 items-center justify-center rounded-lg bg-violet-600 text-white">
          <Clapperboard className="size-4" aria-hidden />
        </span>
        <span className="font-semibold tracking-tight">CineScope AI</span>
      </div>

      <div className="px-3 pb-2">
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="outline"
              className="w-full justify-start"
              onClick={startNewChat}
              disabled={createThread.isPending}
              aria-keyshortcuts="Control+Shift+O Meta+Shift+O"
            >
              {createThread.isPending ? (
                <Loader2 className="animate-spin" aria-hidden />
              ) : (
                <Plus aria-hidden />
              )}
              New chat
              <kbd className="ml-auto text-[10px] font-normal text-muted-foreground">
                {SHORTCUTS.newChat}
              </kbd>
            </Button>
          </TooltipTrigger>
          <TooltipContent side="right">
            New chat ({SHORTCUTS.newChat}) · Focus the input (
            {SHORTCUTS.focusInput})
          </TooltipContent>
        </Tooltip>
      </div>

      {/* Radix wraps content in display:table, which breaks truncation; force block. */}
      <ScrollArea className="min-h-0 flex-1 [&>[data-slot=scroll-area-viewport]>div]:block!">
        <ThreadList onNavigate={onNavigate} />
      </ScrollArea>

      <Separator />
      <div className="space-y-1 p-3">
        <div className="flex items-center gap-3 rounded-lg px-2 py-1.5">
          <div className="min-w-0 flex-1">
            <label htmlFor={approvalId} className="text-sm font-medium">
              Plan approval
            </label>
            <p className="text-xs text-muted-foreground">
              Review the plan before agents run
            </p>
          </div>
          <Tooltip>
            <TooltipTrigger asChild>
              <Switch
                id={approvalId}
                checked={requireApproval}
                onCheckedChange={setRequireApproval}
              />
            </TooltipTrigger>
            <TooltipContent side="right">
              Review the AI's plan before it runs.
            </TooltipContent>
          </Tooltip>
        </div>
        <ThemeToggle />
      </div>
    </div>
  );
}
