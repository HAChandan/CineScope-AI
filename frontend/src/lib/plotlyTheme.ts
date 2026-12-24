import type { ResolvedTheme } from "@/hooks/useTheme";

type Layout = Record<string, unknown>;

const PALETTE = {
  light: {
    text: "#404040",
    muted: "#737373",
    grid: "#e5e5e5",
    hoverBg: "#ffffff",
  },
  dark: {
    text: "#e5e5e5",
    muted: "#a3a3a3",
    grid: "#333333",
    hoverBg: "#262626",
  },
} as const;

const AXIS_KEY = /^[xy]axis\d*$/;

function asObject(value: unknown): Layout {
  return value && typeof value === "object" ? (value as Layout) : {};
}

/**
 * The chart's own layout with theme-aware overrides: transparent background, text and grid
 * colours from the current theme, and no fixed size (the chart fills its panel).
 */
export function themedLayout(layout: Layout, theme: ResolvedTheme): Layout {
  const c = PALETTE[theme];
  const out: Layout = {
    ...layout,
    autosize: true,
    width: undefined,
    height: undefined,
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      ...asObject(layout.font),
      color: c.text,
      family: "Geist Variable, ui-sans-serif, sans-serif",
    },
    margin: { l: 56, r: 16, t: 48, b: 56, ...asObject(layout.margin) },
    hoverlabel: {
      bgcolor: c.hoverBg,
      bordercolor: c.grid,
      font: { color: c.text },
    },
    legend: { ...asObject(layout.legend), font: { color: c.text } },
    modebar: { bgcolor: "rgba(0,0,0,0)", color: c.muted, activecolor: c.text },
  };
  if (layout.title) {
    const title =
      typeof layout.title === "string"
        ? { text: layout.title }
        : asObject(layout.title);
    out.title = {
      ...title,
      font: { ...asObject(title.font), color: c.text, size: 14 },
    };
  }
  const axes = Object.keys(layout).filter((k) => AXIS_KEY.test(k));
  for (const key of axes.length ? axes : ["xaxis", "yaxis"]) {
    const axis = asObject(layout[key]);
    out[key] = {
      ...axis,
      // Room for slanted tick labels so they don't run into the axis title.
      automargin: true,
      gridcolor: c.grid,
      linecolor: c.grid,
      zerolinecolor: c.grid,
      tickfont: { ...asObject(axis.tickfont), color: c.muted },
      title: {
        ...asObject(
          typeof axis.title === "string" ? { text: axis.title } : axis.title,
        ),
        font: { color: c.muted },
        // With automargin, an explicit standoff puts the title below slanted tick labels.
        standoff: 12,
      },
    };
  }
  return out;
}
