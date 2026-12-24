import { Database, Globe, Layers } from "lucide-react";

import { useSuggestedQuestions } from "@/api/meta";
import { Skeleton } from "@/components/ui/skeleton";
import {
  guessQuestionKind,
  QUESTION_KIND_LABEL,
  type QuestionKind,
} from "@/lib/questionKind";
import { cn } from "@/lib/utils";

const KIND_STYLE: Record<
  QuestionKind,
  { icon: typeof Database; className: string }
> = {
  database: { icon: Database, className: "text-blue-600 dark:text-blue-400" },
  web: { icon: Globe, className: "text-emerald-700 dark:text-emerald-400" },
  combined: { icon: Layers, className: "text-violet-600 dark:text-violet-400" },
};

interface SuggestedQuestionsProps {
  onAsk: (question: string) => void;
  disabled?: boolean;
}

export function SuggestedQuestions({
  onAsk,
  disabled = false,
}: SuggestedQuestionsProps) {
  const questions = useSuggestedQuestions();

  if (questions.isPending) {
    return (
      <div
        className="grid w-full gap-3 sm:grid-cols-2"
        aria-label="Loading suggested questions"
      >
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-20 rounded-xl" />
        ))}
      </div>
    );
  }
  if (questions.isError || !questions.data?.length) return null;

  return (
    <ul
      className="grid w-full gap-3 sm:grid-cols-2"
      aria-label="Suggested questions"
    >
      {questions.data.map((question) => {
        const kind = guessQuestionKind(question);
        const { icon: Icon, className } = KIND_STYLE[kind];
        return (
          <li key={question}>
            <button
              type="button"
              onClick={() => onAsk(question)}
              disabled={disabled}
              className="flex h-full w-full flex-col items-start gap-2 rounded-xl border bg-card p-3 text-left text-sm shadow-xs transition-colors outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50 disabled:pointer-events-none disabled:opacity-50"
            >
              <span
                className={cn(
                  "flex items-center gap-1.5 text-xs font-medium",
                  className,
                )}
              >
                <Icon className="size-3.5" aria-hidden />
                {QUESTION_KIND_LABEL[kind]}
              </span>
              <span className="text-card-foreground">{question}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
