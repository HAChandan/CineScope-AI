import { RotateCcw } from "lucide-react";

import { CopyButton } from "@/components/common/CopyButton";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

interface UserMessageProps {
  text: string;
  /** Sends the same question again; omitted to hide the button. */
  onAskAgain?: (question: string) => void;
  /** Asking is not possible right now (a run is going). */
  disabled?: boolean;
}

/** The user's question, with Copy and "Ask again" actions shown on hover or focus. */
export function UserMessage({
  text,
  onAskAgain,
  disabled = false,
}: UserMessageProps) {
  return (
    <div className="group flex items-start justify-end gap-1">
      <div className="mt-1 flex gap-0.5 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100 [@media(hover:none)]:opacity-100">
        <CopyButton text={text} label="Copy question" />
        {onAskAgain && (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label="Ask again"
                disabled={disabled}
                onClick={() => onAskAgain(text)}
              >
                <RotateCcw aria-hidden />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Ask again</TooltipContent>
          </Tooltip>
        )}
      </div>
      <p className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2 text-sm whitespace-pre-wrap text-primary-foreground">
        {text}
      </p>
    </div>
  );
}
