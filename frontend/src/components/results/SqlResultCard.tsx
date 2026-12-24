import { ChevronDown, Code2, TriangleAlert } from "lucide-react";

import { CodeBlock } from "@/components/common/CodeBlock";
import { ResultTable } from "@/components/results/ResultTable";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { SQLResult } from "@/types/api";

interface SqlResultCardProps {
  result: SQLResult;
}

export function SqlResultCard({ result }: SqlResultCardProps) {
  return (
    <article className="animate-in space-y-3 rounded-xl border bg-card p-3 text-card-foreground fade-in-0">
      <header className="flex items-start gap-2">
        <h3 className="flex-1 text-sm font-medium">{result.task}</h3>
        {!result.error && (
          <Badge variant="secondary" className="shrink-0 tabular-nums">
            {result.row_count} {result.row_count === 1 ? "row" : "rows"}
          </Badge>
        )}
      </header>

      {result.error ? (
        <Alert variant="destructive">
          <TriangleAlert aria-hidden />
          <AlertTitle>The query failed</AlertTitle>
          <AlertDescription>
            <p className="break-words">{result.error}</p>
          </AlertDescription>
        </Alert>
      ) : (
        result.summary && (
          <p className="text-sm text-muted-foreground">{result.summary}</p>
        )
      )}

      {result.sql && (
        <Collapsible defaultOpen={Boolean(result.error)}>
          <CollapsibleTrigger className="group/sql flex items-center gap-1.5 rounded-md text-xs font-medium text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50">
            <Code2 className="size-3.5" aria-hidden />
            {result.error ? "Attempted SQL" : "View SQL"}
            <ChevronDown
              className="size-3.5 transition-transform group-data-[state=open]/sql:rotate-180"
              aria-hidden
            />
          </CollapsibleTrigger>
          <CollapsibleContent className="pt-2">
            <CodeBlock code={result.sql} />
          </CollapsibleContent>
        </Collapsible>
      )}

      {!result.error && result.columns.length > 0 && (
        <ResultTable
          columns={result.columns}
          rows={result.rows}
          name={result.task}
        />
      )}
    </article>
  );
}
