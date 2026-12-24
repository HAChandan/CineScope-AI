import type { MouseEvent } from "react";

import { PlanCard } from "@/components/agents/PlanCard";
import { CancelledNote } from "@/components/chat/CancelledNote";
import { ShortAnswer } from "@/components/chat/ShortAnswer";
import { TurnAvatar } from "@/components/chat/TurnAvatar";
import { isCancelledReport } from "@/lib/plan";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/store/uiStore";
import type { Turn } from "@/types/api";

interface AssistantTurnProps {
  turn: Turn;
  /** Position among the saved turns (used to show this turn in the insights panel). */
  index: number;
  /** True when this turn is the one waiting for plan approval. */
  awaitingApproval?: boolean;
}

/**
 * One saved turn from history: the short answer and what the agents produced. Clicking it
 * shows its results in the insights panel; "View report" does the same from the keyboard.
 */
export function AssistantTurn({
  turn,
  index,
  awaitingApproval = false,
}: AssistantTurnProps) {
  const selected = useUiStore((s) => s.selectedTurnIndex === index);
  const selectTurn = useUiStore((s) => s.selectTurn);

  const onClick = (event: MouseEvent) => {
    // Don't steal clicks meant for links/buttons, or a text selection.
    if ((event.target as HTMLElement).closest("a, button")) return;
    if (window.getSelection()?.toString()) return;
    selectTurn(index);
  };

  return (
    // The click is a mouse shortcut; keyboard users have the "View report" button.
    <div
      onClick={onClick}
      data-selected={selected || undefined}
      className={cn(
        "-mx-2 flex cursor-pointer gap-3 rounded-xl p-2 transition-colors hover:bg-muted/40",
        selected && "bg-muted/60 ring-1 ring-border",
      )}
    >
      <TurnAvatar />
      <div className="min-w-0 flex-1 space-y-3">
        {awaitingApproval && turn.plan.length > 0 && (
          <PlanCard steps={turn.plan} awaitingApproval />
        )}
        {isCancelledReport(turn.final_report) ? (
          <CancelledNote />
        ) : turn.final_report ? (
          <ShortAnswer
            report={turn.final_report}
            queries={turn.sql_results.length}
            charts={turn.charts.length}
            sources={turn.sources.length}
            turnIndex={index}
          />
        ) : (
          !awaitingApproval && (
            <p className="text-sm text-muted-foreground italic">
              No answer was recorded for this question.
            </p>
          )
        )}
      </div>
    </div>
  );
}
