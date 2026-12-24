import { Globe } from "lucide-react";

import { AGENTS } from "@/lib/agents";
import { hostname } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Finding } from "@/types/api";

interface ResearchCardProps {
  finding: Finding;
}

export function ResearchCard({ finding }: ResearchCardProps) {
  const accent = AGENTS.research_agent.accent;
  return (
    <article className="space-y-2 rounded-xl border bg-card p-3 text-sm text-card-foreground">
      <h4 className="flex items-start gap-2 font-medium">
        <Globe
          className={cn("mt-0.5 size-3.5 shrink-0", accent.text)}
          aria-hidden
        />
        {finding.task}
      </h4>
      <p className="text-muted-foreground">{finding.summary}</p>
      {finding.sources.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {finding.sources.map((source) => (
            <li key={source.url}>
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                title={source.title}
                className="inline-flex max-w-48 truncate rounded-md border px-1.5 py-0.5 text-xs text-muted-foreground outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50"
              >
                {hostname(source.url)}
              </a>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}
