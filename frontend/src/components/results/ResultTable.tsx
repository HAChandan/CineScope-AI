import { useMemo, useState } from "react";
import { FileDown } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { toCsv } from "@/lib/csv";
import { downloadText, slugify } from "@/lib/download";
import { formatCell, isNumericColumn } from "@/lib/format";
import { cn } from "@/lib/utils";

export const PREVIEW_ROWS = 50;
export const MAX_ROWS = 200;

interface ResultTableProps {
  columns: string[];
  rows: unknown[][];
  /** Used for the CSV file name. */
  name: string;
}

export function ResultTable({ columns, rows, name }: ResultTableProps) {
  const [showAll, setShowAll] = useState(false);
  const numeric = useMemo(
    () => columns.map((_, i) => isNumericColumn(rows, i)),
    [columns, rows],
  );
  const limit = showAll ? MAX_ROWS : PREVIEW_ROWS;
  const visible = rows.slice(0, limit);

  const exportCsv = () =>
    downloadText(
      `${slugify(name, "query")}.csv`,
      toCsv(columns, rows),
      "text/csv;charset=utf-8",
    );

  return (
    <div className="space-y-2">
      <div className="max-h-80 overflow-auto rounded-lg border">
        <table className="w-full caption-bottom text-xs">
          <TableHeader className="sticky top-0 z-10 bg-muted/95 backdrop-blur">
            <TableRow>
              {columns.map((column, i) => (
                <TableHead
                  key={column}
                  className={cn("h-8 text-xs", numeric[i] && "text-right")}
                >
                  {column}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {visible.map((row, r) => (
              <TableRow key={r}>
                {row.map((value, c) => (
                  <TableCell
                    key={c}
                    className={cn(
                      "py-1.5",
                      numeric[c] && "text-right tabular-nums",
                    )}
                  >
                    {formatCell(value)}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </table>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        <span>
          {rows.length > visible.length
            ? `Showing ${visible.length} of ${rows.length} rows`
            : `${rows.length} ${rows.length === 1 ? "row" : "rows"}`}
        </span>
        {!showAll && rows.length > PREVIEW_ROWS && (
          <Button
            variant="link"
            size="xs"
            className="h-auto px-0"
            onClick={() => setShowAll(true)}
          >
            Show all
          </Button>
        )}
        <Button
          variant="outline"
          size="xs"
          className="ml-auto"
          onClick={exportCsv}
          disabled={rows.length === 0}
        >
          <FileDown aria-hidden />
          Export CSV
        </Button>
      </div>
    </div>
  );
}
