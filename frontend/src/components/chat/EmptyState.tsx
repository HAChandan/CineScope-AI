import { Sparkles } from "lucide-react";

import { SuggestedQuestions } from "@/components/chat/SuggestedQuestions";

interface EmptyStateProps {
  onAsk: (question: string) => void;
  disabled?: boolean;
}

export function EmptyState({ onAsk, disabled }: EmptyStateProps) {
  return (
    <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col items-center justify-center gap-6 px-4 py-10">
      <div className="flex flex-col items-center gap-3 text-center">
        <span className="flex size-12 items-center justify-center rounded-2xl bg-violet-600 text-white shadow-sm">
          <Sparkles className="size-6" aria-hidden />
        </span>
        <h2 className="text-xl font-semibold tracking-tight text-balance">
          Ask CineScope AI anything about your rental business
        </h2>
        <p className="max-w-md text-sm text-muted-foreground">
          Agents query the rental database, research the market on the web,
          chart the results and write a cited report.
        </p>
      </div>
      <SuggestedQuestions onAsk={onAsk} disabled={disabled} />
    </div>
  );
}
