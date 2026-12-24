import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { MAX_PLAN_STEPS, MAX_STEP_CHARS } from "@/lib/plan";

export interface EditableStep {
  id: number;
  text: string;
}

interface PlanStepsEditorProps {
  steps: EditableStep[];
  onChange: (steps: EditableStep[]) => void;
  nextId: () => number;
  disabled?: boolean;
}

/** Edit, delete, add and reorder plan steps. */
export function PlanStepsEditor({
  steps,
  onChange,
  nextId,
  disabled = false,
}: PlanStepsEditorProps) {
  const update = (id: number, text: string) =>
    onChange(steps.map((s) => (s.id === id ? { ...s, text } : s)));
  const remove = (id: number) => onChange(steps.filter((s) => s.id !== id));
  const move = (index: number, by: -1 | 1) => {
    const next = [...steps];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    onChange(next);
  };
  const add = () => onChange([...steps, { id: nextId(), text: "" }]);

  return (
    <div className="space-y-2">
      <ol className="space-y-2" aria-label="Plan steps">
        {steps.map((step, i) => (
          <li key={step.id} className="flex items-start gap-2">
            <span className="mt-2 w-5 shrink-0 text-right text-xs text-muted-foreground tabular-nums">
              {i + 1}.
            </span>
            <Textarea
              value={step.text}
              onChange={(e) => update(step.id, e.target.value)}
              aria-label={`Step ${i + 1}`}
              maxLength={MAX_STEP_CHARS}
              rows={2}
              disabled={disabled}
              placeholder="Describe this step"
              className="min-h-0 flex-1 resize-none text-sm"
            />
            <div className="flex shrink-0 flex-col">
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label={`Move step ${i + 1} up`}
                disabled={disabled || i === 0}
                onClick={() => move(i, -1)}
              >
                <ArrowUp aria-hidden />
              </Button>
              <Button
                variant="ghost"
                size="icon-xs"
                aria-label={`Move step ${i + 1} down`}
                disabled={disabled || i === steps.length - 1}
                onClick={() => move(i, 1)}
              >
                <ArrowDown aria-hidden />
              </Button>
            </div>
            <Button
              variant="ghost"
              size="icon-xs"
              className="mt-1 shrink-0 text-muted-foreground hover:text-destructive"
              aria-label={`Delete step ${i + 1}`}
              disabled={disabled}
              onClick={() => remove(step.id)}
            >
              <Trash2 aria-hidden />
            </Button>
          </li>
        ))}
      </ol>
      <Button
        variant="outline"
        size="sm"
        onClick={add}
        disabled={disabled || steps.length >= MAX_PLAN_STEPS}
      >
        <Plus aria-hidden />
        Add step
      </Button>
      {steps.length >= MAX_PLAN_STEPS && (
        <p className="text-xs text-muted-foreground">
          A plan can have at most {MAX_PLAN_STEPS} steps.
        </p>
      )}
    </div>
  );
}
