import type { ReactNode } from "react";
import { ArrowDown } from "lucide-react";

import { ChatInput } from "@/components/chat/ChatInput";
import { MessageList } from "@/components/chat/MessageList";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useAutoScroll } from "@/hooks/useAutoScroll";
import type { RunData } from "@/store/runStore";
import type { ThreadDetail } from "@/types/api";

interface ChatViewProps {
  thread: ThreadDetail | undefined;
  live: RunData | null;
  isLoading: boolean;
  error: Error | null;
  onRetry: () => void;
  onSend: (message: string) => void;
  onStop: () => void;
  streaming: boolean;
  busy?: boolean;
  /** Shown above the input (the minimized plan-approval banner). */
  banner?: ReactNode;
  /** The input is locked for a reason other than streaming (e.g. a plan awaits approval). */
  inputLockedReason?: string;
}

export function ChatView({
  thread,
  live,
  isLoading,
  error,
  onRetry,
  onSend,
  onStop,
  streaming,
  busy,
  banner,
  inputLockedReason,
}: ChatViewProps) {
  const { contentRef, showJump, jumpToLatest } = useAutoScroll<HTMLDivElement>(
    thread?.thread_id ?? live?.threadId,
  );
  // Asking something new always follows the answer.
  const send = (message: string) => {
    jumpToLatest();
    onSend(message);
  };

  return (
    <div className="relative flex h-full min-h-0 flex-col">
      <ScrollArea className="min-h-0 flex-1 [&>[data-slot=scroll-area-viewport]>div]:block! [&>[data-slot=scroll-area-viewport]>div]:min-h-full">
        <MessageList
          thread={thread}
          live={live}
          isLoading={isLoading}
          error={error}
          onRetry={onRetry}
          onAsk={send}
          busy={busy || streaming || Boolean(inputLockedReason)}
        />
        <div ref={contentRef} aria-hidden />
      </ScrollArea>
      <div className="relative shrink-0 space-y-2 px-4 pt-2 pb-3">
        {showJump && (
          <Button
            variant="secondary"
            size="sm"
            className="absolute -top-10 left-1/2 -translate-x-1/2 rounded-full shadow-md"
            onClick={jumpToLatest}
          >
            <ArrowDown aria-hidden />
            Jump to latest
          </Button>
        )}
        {banner}
        <ChatInput
          onSend={send}
          onStop={onStop}
          streaming={streaming}
          disabled={busy || Boolean(inputLockedReason)}
          placeholder={inputLockedReason}
        />
      </div>
    </div>
  );
}
