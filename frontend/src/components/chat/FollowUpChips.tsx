import { CornerDownRight } from "lucide-react";

import { Button } from "@/components/ui/button";

const FOLLOW_UPS = [
  "Break down by store",
  "Show monthly trend",
  "Compare with market trends",
];

interface FollowUpChipsProps {
  onAsk: (question: string) => void;
  disabled?: boolean;
}

/** Suggested follow-up questions after the latest answer. */
export function FollowUpChips({ onAsk, disabled = false }: FollowUpChipsProps) {
  return (
    <div
      role="group"
      aria-label="Follow-up questions"
      className="flex flex-wrap gap-2 pl-11"
    >
      {FOLLOW_UPS.map((question) => (
        <Button
          key={question}
          variant="outline"
          size="sm"
          className="h-7 rounded-full text-xs"
          disabled={disabled}
          onClick={() => onAsk(question)}
        >
          <CornerDownRight aria-hidden />
          {question}
        </Button>
      ))}
    </div>
  );
}
