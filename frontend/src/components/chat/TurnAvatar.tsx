import { AGENTS } from "@/lib/agents";
import { cn } from "@/lib/utils";

export function TurnAvatar() {
  const supervisor = AGENTS.supervisor;
  return (
    <span
      className={cn(
        "mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-lg",
        supervisor.accent.bg,
      )}
    >
      <supervisor.icon
        className={cn("size-4", supervisor.accent.text)}
        aria-hidden
      />
    </span>
  );
}
