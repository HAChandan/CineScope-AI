import { Hourglass, ListChecks } from "lucide-react";

import { cn } from "@/lib/utils";

interface PlanCardProps {
  steps: string[];
  awaitingApproval?: boolean;
  /** The plan was rejected. */
  muted?: boolean;
}

export function PlanCard({
  steps,
  awaitingApproval = false,
  muted = false,
}: PlanCardProps) {
  return (
    <section
      aria-label="Plan"
      className={cn(
        "animate-in rounded-xl border bg-card p-3 text-sm text-card-foreground fade-in-0",
        muted &&
          "text-muted-foreground line-through decoration-muted-foreground/40 opacity-70",
      )}
    >
      <h3 className="mb-2 flex items-center gap-2 text-xs font-medium text-muted-foreground">
        <ListChecks className="size-3.5" aria-hidden />
        Plan
      </h3>
      <ol className="list-decimal space-y-1 pl-5 marker:text-muted-foreground">
        {steps.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>
      {awaitingApproval && (
        <p className="mt-3 flex items-center gap-2 rounded-lg bg-amber-500/10 px-2.5 py-1.5 text-xs font-medium text-amber-700 dark:text-amber-400">
          <Hourglass className="size-3.5" aria-hidden />
          Waiting for your approval
        </p>
      )}
    </section>
  );
}
