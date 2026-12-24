import { lazy, Suspense, type ReactNode } from "react";
import {
  Ban,
  BarChart3,
  FileText,
  Link2,
  Table2,
  type LucideIcon,
} from "lucide-react";

import { ChartsView } from "@/components/results/ChartsView";
import { PanelEmptyState } from "@/components/results/PanelEmptyState";
import { ReportView } from "@/components/results/ReportView";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { isCancelledReport } from "@/lib/plan";
import { useUiStore, type InsightsTab } from "@/store/uiStore";
import type { Review } from "@/store/runStore";
import type { Turn } from "@/types/api";

// Loaded on first use: the SQL highlighter and the sources list aren't needed to start.
const DataView = lazy(() =>
  import("@/components/results/DataView").then((m) => ({
    default: m.DataView,
  })),
);
const SourcesView = lazy(() =>
  import("@/components/results/SourcesView").then((m) => ({
    default: m.SourcesView,
  })),
);

function TabLoading() {
  return (
    <div className="space-y-3 p-4" aria-label="Loading">
      <Skeleton className="h-24 w-full" />
      <Skeleton className="h-40 w-full" />
    </div>
  );
}

/** What the panel shows: a saved turn, or the live run (with its reviews and streaming flag). */
export interface PanelContent {
  turn: Turn;
  reviews?: Review[];
  streaming?: boolean;
}

interface TabDef {
  value: InsightsTab;
  label: string;
  icon: LucideIcon;
  empty: string;
  count?: (turn: Turn) => number;
  render: (content: PanelContent) => ReactNode | null;
}

const TABS: TabDef[] = [
  {
    value: "report",
    label: "Report",
    icon: FileText,
    empty:
      "The final report appears here, with key numbers, market context and recommendations.",
    render: ({ turn, reviews, streaming }) =>
      isCancelledReport(turn.final_report) ? (
        <PanelEmptyState
          icon={Ban}
          title="Cancelled by you"
          description="You rejected the plan, so no agents ran for this question."
        />
      ) : turn.final_report ? (
        <ReportView
          report={turn.final_report}
          sources={turn.sources}
          question={turn.question}
          reviews={reviews}
          streaming={streaming}
        />
      ) : null,
  },
  {
    value: "data",
    label: "Data",
    icon: Table2,
    empty:
      "The SQL queries the agents ran and their result tables appear here.",
    count: (turn) => turn.sql_results.length,
    render: ({ turn }) =>
      turn.sql_results.length ? <DataView results={turn.sql_results} /> : null,
  },
  {
    value: "charts",
    label: "Charts",
    icon: BarChart3,
    empty: "Charts and key insights from the Data Analyst appear here.",
    count: (turn) => turn.charts.length,
    render: ({ turn }) =>
      turn.charts.length || turn.insights.length ? (
        <ChartsView charts={turn.charts} insights={turn.insights} />
      ) : null,
  },
  {
    value: "sources",
    label: "Sources",
    icon: Link2,
    empty:
      "Web sources cited in the report, and what the research found, appear here.",
    count: (turn) => turn.sources.length,
    render: ({ turn }) =>
      turn.sources.length || turn.research_findings.length ? (
        <SourcesView sources={turn.sources} findings={turn.research_findings} />
      ) : null,
  },
];

interface InsightsPanelProps {
  /** Undefined for a new chat. */
  content?: PanelContent;
}

/** Report · Data · Charts · Sources for one turn. */
export function InsightsPanel({ content }: InsightsPanelProps) {
  const tab = useUiStore((s) => s.insightsTab);
  const pickTab = useUiStore((s) => s.pickInsightsTab);

  return (
    <Tabs
      value={tab}
      onValueChange={(value) => pickTab(value as InsightsTab)}
      className="flex h-full min-h-0 flex-col gap-0"
    >
      <div className="flex h-12 shrink-0 items-center border-b px-3">
        <TabsList aria-label="Results" className="w-full">
          {TABS.map(({ value, label, icon: Icon, count }) => {
            const n = content && count ? count(content.turn) : 0;
            return (
              <TabsTrigger
                key={value}
                value={value}
                aria-label={n ? `${label} (${n})` : label}
              >
                <Icon aria-hidden />
                <span className="max-sm:sr-only">{label}</span>
                {n > 0 && (
                  <span
                    aria-hidden
                    className="rounded-full bg-muted-foreground/15 px-1.5 text-[10px] leading-4 font-medium tabular-nums"
                  >
                    {n}
                  </span>
                )}
              </TabsTrigger>
            );
          })}
        </TabsList>
      </div>
      {TABS.map(({ value, label, icon, empty, render }) => (
        <TabsContent key={value} value={value} className="min-h-0 flex-1">
          <ScrollArea className="h-full [&>[data-slot=scroll-area-viewport]>div]:block!">
            <Suspense fallback={<TabLoading />}>
              {(content && render(content)) ?? (
                <PanelEmptyState
                  icon={icon}
                  title={`No ${label.toLowerCase()} yet`}
                  description={empty}
                />
              )}
            </Suspense>
          </ScrollArea>
        </TabsContent>
      ))}
    </Tabs>
  );
}
