import { useRef, useState } from "react";
import { Check, PencilLine, X } from "lucide-react";

import {
  PlanStepsEditor,
  type EditableStep,
} from "@/components/approval/PlanStepsEditor";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cleanSteps, planChanged } from "@/lib/plan";
import type { ApprovalDecision } from "@/types/api";

interface PlanApprovalDialogProps {
  open: boolean;
  /** Closing (Esc, ✕, outside click) only minimizes: the plan stays pending. */
  onMinimize: () => void;
  question: string;
  plan: string[];
  onDecide: (decision: ApprovalDecision, plan?: string[]) => void;
}

/**
 * Review the supervisor's plan before any agent runs. Mount it with a `key` per pending plan,
 * so a new plan starts from fresh edit state.
 */
export function PlanApprovalDialog({
  open,
  onMinimize,
  question,
  plan,
  onDecide,
}: PlanApprovalDialogProps) {
  const idRef = useRef(plan.length);
  const [steps, setSteps] = useState<EditableStep[]>(() =>
    plan.map((text, id) => ({ id, text })),
  );
  const edited = steps.map((s) => s.text);
  const changed = planChanged(plan, edited);
  const editedValid = cleanSteps(edited).length > 0;

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onMinimize()}>
      <DialogContent className="max-h-[90svh] gap-4 overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Review the plan</DialogTitle>
          <DialogDescription>
            The agents will follow these steps to answer:{" "}
            <span className="font-medium text-foreground">“{question}”</span>.
            Edit, reorder or remove steps, or reject the plan to cancel.
          </DialogDescription>
        </DialogHeader>

        <PlanStepsEditor
          steps={steps}
          onChange={setSteps}
          nextId={() => idRef.current++}
        />

        <DialogFooter className="gap-2 sm:justify-between">
          <Button variant="destructive" onClick={() => onDecide("reject")}>
            <X aria-hidden />
            Reject
          </Button>
          <div className="flex flex-col-reverse gap-2 sm:flex-row">
            <Button
              variant="outline"
              disabled={!changed || !editedValid}
              onClick={() => onDecide("edit", cleanSteps(edited))}
            >
              <PencilLine aria-hidden />
              Approve with edits
            </Button>
            <Button onClick={() => onDecide("approve")} disabled={changed}>
              <Check aria-hidden />
              Approve
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
