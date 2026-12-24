import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ReportView } from "@/components/results/ReportView";
import { PREVIEW_ROWS, ResultTable } from "@/components/results/ResultTable";
import { TooltipProvider } from "@/components/ui/tooltip";
import { linkCitations, sourceForHref } from "@/lib/citations";
import { toCsv } from "@/lib/csv";
import { slugify } from "@/lib/download";
import { formatCell, isNumericColumn } from "@/lib/format";
import { themedLayout } from "@/lib/plotlyTheme";

const sources = [
  { title: "Streaming report", url: "https://a.example/report" },
  { title: "Genre trends", url: "https://b.example/trends" },
];

describe("linkCitations", () => {
  it("links [n] and adjacent [n][m] to sources that exist", () => {
    expect(linkCitations("Sports is up [1][2]. Not [3].", sources)).toBe(
      "Sports is up [\\[1\\]](#cite-1)[\\[2\\]](#cite-2). Not [3].",
    );
  });

  it("leaves code, existing links and reference definitions alone", () => {
    const md =
      "Use `arr[1]` here.\n\n```sql\nSELECT a[1]\n```\n\n[1](https://x.example) and [1]: def";
    expect(linkCitations(md, sources)).toBe(md);
  });

  it("maps #cite-n back to the source", () => {
    expect(sourceForHref("#cite-2", sources)).toEqual(sources[1]);
    expect(sourceForHref("#cite-9", sources)).toBeNull();
    expect(sourceForHref("https://x.example", sources)).toBeNull();
  });
});

describe("toCsv", () => {
  it("writes an Excel-friendly CSV", () => {
    const csv = toCsv(
      ["name", "note", "amount"],
      [
        ["Sci-Fi, Drama", 'say "hi"', 4336.01],
        ["=SUM(A1)", null, -2],
      ],
    );
    expect(csv).toBe(
      '\uFEFFname,note,amount\r\n"Sci-Fi, Drama","say ""hi""",4336.01\r\n\'=SUM(A1),,-2\r\n',
    );
  });
});

describe("format helpers", () => {
  it("formats cells and detects numeric columns", () => {
    expect(formatCell(4892.1934)).toMatch(/4.?892[.,]19/);
    expect(formatCell(null)).toBe("—");
    expect(
      isNumericColumn(
        [
          [1, "a"],
          [null, "b"],
          [2.5, "c"],
        ],
        0,
      ),
    ).toBe(true);
    expect(
      isNumericColumn(
        [
          [1, "a"],
          [null, "b"],
          [2.5, "c"],
        ],
        1,
      ),
    ).toBe(false);
    expect(isNumericColumn([[null], [null]], 0)).toBe(false);
  });

  it("slugifies file names", () => {
    expect(slugify("Revenue by store (2007)!")).toBe("revenue-by-store-2007");
    expect(slugify("???", "query")).toBe("query");
  });
});

describe("themedLayout", () => {
  it("makes the background transparent and recolours text and axes for the theme", () => {
    const layout = themedLayout(
      {
        title: { text: "Revenue" },
        xaxis: { title: { text: "Category" } },
        width: 900,
        height: 500,
      },
      "dark",
    );
    expect(layout.paper_bgcolor).toBe("rgba(0,0,0,0)");
    expect(layout.width).toBeUndefined();
    expect(layout.height).toBeUndefined();
    expect((layout.font as { color: string }).color).toBe("#e5e5e5");
    expect(layout.xaxis).toMatchObject({
      gridcolor: "#333333",
      title: { text: "Category" },
    });
    expect(layout.yaxis).toBeUndefined();
    expect(layout.title).toMatchObject({ text: "Revenue" });
  });

  it("styles default axes when the figure names none", () => {
    const layout = themedLayout({}, "light");
    expect(layout.xaxis).toMatchObject({ gridcolor: "#e5e5e5" });
    expect(layout.yaxis).toMatchObject({ gridcolor: "#e5e5e5" });
  });
});

describe("ReportView", () => {
  it("renders citations as links to the source, opening in a new tab", () => {
    render(
      <TooltipProvider>
        <ReportView
          report={"## Summary\n\nSports is trending [2]."}
          sources={sources}
          question="Q"
        />
      </TooltipProvider>,
    );
    const link = screen.getByRole("link", { name: "Source: Genre trends" });
    expect(link).toHaveAttribute("href", "https://b.example/trends");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveTextContent("[2]");
    expect(
      screen.getByRole("button", { name: "Copy report" }),
    ).toBeInTheDocument();
  });

  it("hides the toolbar while streaming", () => {
    render(
      <TooltipProvider>
        <ReportView report="Draft" sources={[]} question="Q" streaming />
      </TooltipProvider>,
    );
    expect(
      screen.queryByRole("button", { name: "Copy report" }),
    ).not.toBeInTheDocument();
  });
});

describe("ResultTable", () => {
  it("shows the first 50 rows, then all of them, right-aligning numbers", () => {
    const rows = Array.from({ length: 120 }, (_, i) => [`film ${i}`, i * 1.5]);
    render(
      <ResultTable columns={["film", "revenue"]} rows={rows} name="Films" />,
    );
    expect(screen.getAllByRole("row")).toHaveLength(PREVIEW_ROWS + 1);
    expect(
      screen.getByText(`Showing ${PREVIEW_ROWS} of 120 rows`),
    ).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "revenue" })).toHaveClass(
      "text-right",
    );
    fireEvent.click(screen.getByRole("button", { name: "Show all" }));
    expect(screen.getAllByRole("row")).toHaveLength(121);
  });
});
