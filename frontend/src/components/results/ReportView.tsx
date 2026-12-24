import { useMemo, type ComponentProps } from "react";
import { Download } from "lucide-react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { CopyButton } from "@/components/common/CopyButton";
import { ReviewStatus } from "@/components/results/ReviewStatus";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { linkCitations, sourceForHref } from "@/lib/citations";
import { downloadText, slugify } from "@/lib/download";
import type { Review } from "@/store/runStore";
import type { Source } from "@/types/api";

interface ReportViewProps {
  report: string;
  sources: Source[];
  question: string;
  reviews?: Review[];
  /** The writer is still streaming this text. */
  streaming?: boolean;
}

function makeComponents(sources: Source[]): Components {
  return {
    a({
      href,
      children,
      node: _node,
      ...props
    }: ComponentProps<"a"> & { node?: unknown }) {
      const source = sourceForHref(href, sources);
      if (source) {
        return (
          <Tooltip>
            <TooltipTrigger asChild>
              <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                className="no-underline font-medium text-violet-600 hover:underline dark:text-violet-400"
                aria-label={`Source: ${source.title}`}
              >
                {children}
              </a>
            </TooltipTrigger>
            <TooltipContent className="max-w-72">{source.title}</TooltipContent>
          </Tooltip>
        );
      }
      return (
        <a href={href} target="_blank" rel="noopener noreferrer" {...props}>
          {children}
        </a>
      );
    },
    table({ node: _node, ...props }) {
      return (
        <div className="overflow-x-auto">
          <table {...props} />
        </div>
      );
    },
  };
}

export function ReportView({
  report,
  sources,
  question,
  reviews = [],
  streaming = false,
}: ReportViewProps) {
  const markdown = useMemo(
    () => linkCitations(report, sources),
    [report, sources],
  );
  const components = useMemo(() => makeComponents(sources), [sources]);

  return (
    <div className="p-4">
      {!streaming && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <ReviewStatus reviews={reviews} />
          <div className="ml-auto flex items-center gap-1">
            <CopyButton text={report} label="Copy report" showLabel />
            <Button
              variant="ghost"
              size="xs"
              onClick={() =>
                downloadText(
                  `${slugify(question, "report")}.md`,
                  report,
                  "text/markdown;charset=utf-8",
                )
              }
            >
              <Download aria-hidden />
              Download .md
            </Button>
          </div>
        </div>
      )}
      <article
        aria-busy={streaming}
        className="prose prose-sm max-w-none dark:prose-invert prose-headings:tracking-tight prose-a:break-words"
      >
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
          {markdown}
        </ReactMarkdown>
        {streaming && (
          <span
            aria-hidden
            className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-foreground/60 align-text-bottom"
          />
        )}
      </article>
    </div>
  );
}
