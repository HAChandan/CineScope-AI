import { ExternalLink } from "lucide-react";

import { ResearchCard } from "@/components/results/ResearchCard";
import { hostname } from "@/lib/format";
import type { Finding, Source } from "@/types/api";

interface SourcesViewProps {
  sources: Source[];
  findings: Finding[];
}

/** The numbered sources the report cites ([n] = n-th entry), then each research summary. */
export function SourcesView({ sources, findings }: SourcesViewProps) {
  return (
    <div className="space-y-4 p-4">
      {sources.length > 0 && (
        <ol className="space-y-2" aria-label="Sources">
          {sources.map((source, i) => (
            <li key={source.url} id={`source-${i + 1}`}>
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="flex gap-3 rounded-lg border p-3 text-sm transition-colors outline-none hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring/50"
              >
                <span className="text-xs text-muted-foreground tabular-nums">
                  [{i + 1}]
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">
                    {source.title || hostname(source.url)}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {hostname(source.url)}
                  </span>
                </span>
                <ExternalLink
                  className="size-3.5 shrink-0 text-muted-foreground"
                  aria-hidden
                />
                <span className="sr-only">(opens in a new tab)</span>
              </a>
            </li>
          ))}
        </ol>
      )}
      {findings.length > 0 && (
        <section aria-labelledby="research-heading" className="space-y-2">
          <h3
            id="research-heading"
            className="text-xs font-medium text-muted-foreground"
          >
            Research findings
          </h3>
          {findings.map((finding, i) => (
            <ResearchCard key={i} finding={finding} />
          ))}
        </section>
      )}
    </div>
  );
}
