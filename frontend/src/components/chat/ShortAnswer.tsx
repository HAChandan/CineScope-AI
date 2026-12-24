import { FileText } from "lucide-react";
import ReactMarkdown from "react-markdown";

import { Button } from "@/components/ui/button";
import { firstParagraph } from "@/lib/report";
import { useUiStore } from "@/store/uiStore";

interface ShortAnswerProps {
  report: string;
  queries: number;
  charts: number;
  sources: number;
  /** The saved turn this answer belongs to; null for the live run. */
  turnIndex: number | null;
}

function plural(n: number, word: string): string {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** The report's first paragraph, what was produced, and a button to open the full report. */
export function ShortAnswer({
  report,
  queries,
  charts,
  sources,
  turnIndex,
}: ShortAnswerProps) {
  const setInsightsTab = useUiStore((s) => s.setInsightsTab);
  const setMobileView = useUiStore((s) => s.setMobileView);
  const selectTurn = useUiStore((s) => s.selectTurn);
  const answer = firstParagraph(report);
  const facts = [
    queries > 0 && plural(queries, "query"),
    charts > 0 && plural(charts, "chart"),
    sources > 0 && plural(sources, "source"),
  ].filter(Boolean);

  const openReport = () => {
    selectTurn(turnIndex);
    setInsightsTab("report");
    setMobileView("results");
  };

  return (
    <div className="animate-in space-y-2 fade-in-0">
      {answer && (
        <div className="prose prose-sm max-w-none dark:prose-invert">
          <ReactMarkdown>{answer}</ReactMarkdown>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        {facts.length > 0 && <span>{facts.join(" · ")}</span>}
        <Button variant="outline" size="xs" onClick={openReport}>
          <FileText aria-hidden />
          View report
        </Button>
      </div>
    </div>
  );
}
