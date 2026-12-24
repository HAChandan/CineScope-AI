import { useState } from "react";
import { Check, CircleSlash, X } from "lucide-react";

import { getAgent } from "@/lib/agents";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AgentStepState } from "@/store/runStore";

const LONG_TASK_CHARS = 140;

interface AgentStepProps {
  step: AgentStepState;
}

function StatusIcon({
  step,
  dotClass,
}: {
  step: AgentStepState;
  dotClass: string;
}) {
  switch (step.status) {
    case "running":
      return (
        <span className="relative flex size-2.5" aria-label="Running">
          <span
            className={cn(
              "absolute inline-flex size-full animate-ping rounded-full opacity-60",
              dotClass,
            )}
          />
          <span
            className={cn(
              "relative inline-flex size-2.5 rounded-full",
              dotClass,
            )}
          />
        </span>
      );
    case "ok":
      return (
        <Check
          className="size-4 text-emerald-600 dark:text-emerald-400"
          aria-label="Done"
        />
      );
    case "error":
      return <X className="size-4 text-destructive" aria-label="Failed" />;
    case "stopped":
      return (
        <CircleSlash
          className="size-3.5 text-muted-foreground"
          aria-label="Stopped"
        />
      );
  }
}

export function AgentStep({ step }: AgentStepProps) {
  const agent = getAgent(step.agent);
  const [expanded, setExpanded] = useState(false);
  const long = step.task.length > LONG_TASK_CHARS;

  return (
    <li className="flex animate-in gap-3 fade-in-0 slide-in-from-bottom-1">
      <span
        className={cn(
          "flex size-7 shrink-0 items-center justify-center rounded-lg",
          agent.accent.bg,
        )}
      >
        <agent.icon className={cn("size-4", agent.accent.text)} aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2 text-sm">
          <span className="font-medium">{agent.label}</span>
          <StatusIcon step={step} dotClass={agent.accent.dot} />
          {step.durationMs !== undefined && (
            <span className="ml-auto text-xs text-muted-foreground tabular-nums">
              {formatDuration(step.durationMs)}
            </span>
          )}
        </div>
        {step.task && (
          <p
            className={cn(
              "text-xs text-muted-foreground",
              !expanded && "line-clamp-2",
            )}
          >
            {step.task}
          </p>
        )}
        {long && (
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            aria-expanded={expanded}
            className="mt-0.5 rounded text-xs font-medium text-foreground/80 underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring/50"
          >
            {expanded ? "Show less" : "Show more"}
          </button>
        )}
      </div>
    </li>
  );
}
