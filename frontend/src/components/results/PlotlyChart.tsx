import { useEffect, useMemo, useRef } from "react";
import Plotly from "plotly.js-dist-min";
import createPlotlyComponent from "react-plotly.js/factory";

import { useTheme } from "@/hooks/useTheme";
import { themedLayout } from "@/lib/plotlyTheme";
import type { ChartSpec } from "@/types/api";

// Loaded through React.lazy (see ChartsView): Plotly is large and lands in its own chunk.
const Plot = createPlotlyComponent(Plotly);
const PlotlyApi = Plotly as { Plots: { resize: (el: HTMLElement) => void } };

export const CHART_HEIGHT = 360;
const CONFIG = { displaylogo: false, responsive: true };

interface PlotlyChartProps {
  chart: ChartSpec;
}

export function PlotlyChart({ chart }: PlotlyChartProps) {
  const { resolvedTheme } = useTheme();
  const wrapperRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<HTMLElement | null>(null);

  // Plotly mutates what it's given; work on copies so the cached data stays intact.
  const data = useMemo(
    () => structuredClone(chart.figure.data),
    [chart.figure.data],
  );
  const layout = useMemo(
    () =>
      themedLayout(structuredClone(chart.figure.layout ?? {}), resolvedTheme),
    [chart.figure.layout, resolvedTheme],
  );

  // useResizeHandler only reacts to window resizes; the panel also changes width when the
  // sidebar collapses or the layout switches, so watch the wrapper itself.
  useEffect(() => {
    const wrapper = wrapperRef.current;
    if (!wrapper) return;
    const observer = new ResizeObserver(() => {
      if (graphRef.current) PlotlyApi.Plots.resize(graphRef.current);
    });
    observer.observe(wrapper);
    return () => observer.disconnect();
  }, []);

  return (
    <div ref={wrapperRef} className="w-full">
      <Plot
        data={data}
        layout={layout}
        config={CONFIG}
        useResizeHandler
        style={{ width: "100%", height: CHART_HEIGHT }}
        onInitialized={(_figure, graphDiv) => {
          graphRef.current = graphDiv;
        }}
        onUpdate={(_figure, graphDiv) => {
          graphRef.current = graphDiv;
        }}
      />
    </div>
  );
}
