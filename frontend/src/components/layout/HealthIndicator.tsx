import { useHealth } from "@/api/meta";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/** Green: API and database up. Amber: API up, database down. Red: API unreachable. */
export function HealthIndicator() {
  const health = useHealth();

  let tone = "bg-muted-foreground/40";
  let label = "Checking the backend…";
  if (health.isError) {
    tone = "bg-red-500";
    label = "Backend unreachable. Is the API running?";
  } else if (health.data?.status === "ok") {
    tone = "bg-emerald-500";
    label = `Backend online · ${health.data.llm_provider}`;
  } else if (health.data) {
    tone = "bg-amber-500";
    label = "Backend online, but the database is unreachable";
  }

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span
          role="status"
          tabIndex={0}
          aria-label={label}
          className="flex size-6 items-center justify-center rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
        >
          <span className={cn("size-2.5 rounded-full", tone)} />
        </span>
      </TooltipTrigger>
      <TooltipContent>{label}</TooltipContent>
    </Tooltip>
  );
}
