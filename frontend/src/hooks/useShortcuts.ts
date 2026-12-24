import { useEffect } from "react";
import { toast } from "sonner";

import { useCreateThread } from "@/api/threads";
import { focusChatInput } from "@/lib/shortcuts";

/** Global shortcuts: Ctrl/⌘+K focuses the input, Ctrl/⌘+Shift+O starts a new chat. */
export function useShortcuts() {
  const createThread = useCreateThread();
  const { mutate: create, isPending } = createThread;
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      const key = event.key.toLowerCase();
      if (key === "k" && !event.shiftKey) {
        event.preventDefault();
        focusChatInput();
      } else if (key === "o" && event.shiftKey) {
        event.preventDefault();
        if (isPending) return;
        create(undefined, {
          onError: (error) =>
            toast.error("Couldn't start a new chat", {
              description: error.message,
            }),
        });
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [create, isPending]);
}
