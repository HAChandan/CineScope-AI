import {
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { ArrowUp, Square } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { CHAT_INPUT_ID, SHORTCUTS } from "@/lib/shortcuts";
import { cn } from "@/lib/utils";

const MAX_HEIGHT_PX = 200;
/** The backend's limit (`MAX_MESSAGE_CHARS`). */
export const MAX_MESSAGE_CHARS = 2000;
const COUNTER_FROM = 1500;

interface ChatInputProps {
  onSend: (message: string) => void;
  disabled?: boolean;
  /** A run is streaming: the input is locked and Stop replaces Send. */
  streaming?: boolean;
  onStop?: () => void;
  placeholder?: string;
}

/** Auto-sizing input: Enter sends, Shift+Enter adds a new line. */
export function ChatInput({
  onSend,
  disabled = false,
  streaming = false,
  onStop,
  placeholder = "Ask about your business…",
}: ChatInputProps) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const hintId = useId();
  const locked = disabled || streaming;
  const canSend = !locked && value.trim().length > 0;
  const counterId = useId();
  const showCounter = value.length >= COUNTER_FROM;

  // Grow with the content up to MAX_HEIGHT_PX, then scroll.
  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  }, [value]);

  const send = () => {
    if (!canSend) return;
    onSend(value.trim());
    setValue("");
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    send();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // isComposing: don't send while an IME (e.g. Japanese input) is composing text.
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      send();
    }
  };

  return (
    <form onSubmit={onSubmit} className="mx-auto w-full max-w-3xl">
      <div className="flex items-end gap-2 rounded-2xl border bg-card p-2 shadow-sm focus-within:ring-2 focus-within:ring-ring/40">
        <Textarea
          ref={textareaRef}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
          rows={1}
          placeholder={placeholder}
          id={CHAT_INPUT_ID}
          aria-label="Message"
          aria-describedby={showCounter ? `${hintId} ${counterId}` : hintId}
          maxLength={MAX_MESSAGE_CHARS}
          disabled={locked}
          className="max-h-[200px] min-h-9 flex-1 resize-none border-0 bg-transparent px-2 py-1.5 shadow-none focus-visible:ring-0 dark:bg-transparent"
        />
        {streaming ? (
          <Button
            type="button"
            size="icon"
            variant="secondary"
            className="shrink-0 rounded-xl"
            onClick={onStop}
            aria-label="Stop"
          >
            <Square className="fill-current" aria-hidden />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="shrink-0 rounded-xl"
            disabled={!canSend}
            aria-label="Send"
          >
            <ArrowUp aria-hidden />
          </Button>
        )}
      </div>
      <p
        id={hintId}
        className="mt-1.5 text-center text-[11px] text-muted-foreground"
      >
        Enter to send · Shift+Enter for a new line · {SHORTCUTS.focusInput} to
        focus
        {showCounter && (
          <span
            id={counterId}
            className={cn(
              "ml-2 tabular-nums",
              value.length >= MAX_MESSAGE_CHARS &&
                "font-medium text-destructive",
            )}
          >
            {value.length} / {MAX_MESSAGE_CHARS}
          </span>
        )}
      </p>
    </form>
  );
}
