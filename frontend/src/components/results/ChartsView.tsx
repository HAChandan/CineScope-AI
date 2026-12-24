import { lazy, Suspense } from "react";

import { InsightsList } from "@/components/results/InsightsList";
import { Skeleton } from "@/components/ui/skeleton";
import type { ChartSpec } from "@/types/api";

const PlotlyChart = lazy(() =>
  import("@/components/results/PlotlyChart").then((m) => ({
    default: m.PlotlyChart,
  })),
);

interface ChartsViewProps {
  charts: ChartSpec[];
  insights: string[];
}

export function ChartsView({ charts, insights }: ChartsViewProps) {
  return (
    <div className="space-y-3 p-4">
      {insights.length > 0 && <InsightsList items={insights} />}
      {charts.map((chart) => (
        <figure
          key={chart.id}
          className="animate-in rounded-xl border bg-card p-2 fade-in-0"
        >
          <figcaption className="sr-only">{chart.title}</figcaption>
          <Suspense
            fallback={
              <Skeleton
                className="h-[360px] w-full rounded-lg"
                aria-label="Loading chart"
              />
            }
          >
            <PlotlyChart chart={chart} />
          </Suspense>
        </figure>
      ))}
    </div>
  );
}
