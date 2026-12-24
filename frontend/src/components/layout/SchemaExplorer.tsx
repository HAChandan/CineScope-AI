import { useState } from "react";
import { Database, Search } from "lucide-react";

import { useSchema } from "@/api/meta";
import { ErrorBanner } from "@/components/common/ErrorBanner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

/** A sheet listing the database's tables and columns, so users know what they can ask about. */
export function SchemaExplorer() {
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <Tooltip>
        <TooltipTrigger asChild>
          <SheetTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Browse the database schema"
            >
              <Database aria-hidden />
            </Button>
          </SheetTrigger>
        </TooltipTrigger>
        <TooltipContent>Database schema</TooltipContent>
      </Tooltip>
      <SheetContent
        side="right"
        className="flex w-full flex-col gap-0 sm:max-w-sm"
      >
        <SheetHeader>
          <SheetTitle>Database schema</SheetTitle>
          <SheetDescription>
            The tables and columns the agents can query.
          </SheetDescription>
        </SheetHeader>
        {open && <SchemaList />}
      </SheetContent>
    </Sheet>
  );
}

function SchemaList() {
  const schema = useSchema();
  const [filter, setFilter] = useState("");
  const term = filter.trim().toLowerCase();
  const tables = (schema.data ?? [])
    .map((t) => ({
      ...t,
      columns: t.table.toLowerCase().includes(term)
        ? t.columns
        : t.columns.filter((c) => c.name.toLowerCase().includes(term)),
    }))
    .filter((t) => t.columns.length > 0);

  if (schema.isPending) {
    return (
      <div className="space-y-3 p-4" aria-label="Loading schema">
        {Array.from({ length: 6 }, (_, i) => (
          <Skeleton key={i} className="h-16 w-full" />
        ))}
      </div>
    );
  }
  if (schema.error) {
    return (
      <div className="p-4">
        <ErrorBanner
          title="Couldn't load the schema"
          message={schema.error.message}
          action={
            <Button
              variant="outline"
              size="sm"
              onClick={() => void schema.refetch()}
            >
              Try again
            </Button>
          }
        />
      </div>
    );
  }
  return (
    <>
      <div className="relative px-4 pb-3">
        <Search
          className="pointer-events-none absolute top-2.5 left-6.5 size-4 text-muted-foreground"
          aria-hidden
        />
        <Input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter tables and columns"
          aria-label="Filter tables and columns"
          className="pl-8"
        />
      </div>
      <ScrollArea className="min-h-0 flex-1 border-t [&>[data-slot=scroll-area-viewport]>div]:block!">
        {tables.length === 0 ? (
          <p className="p-6 text-center text-sm text-muted-foreground">
            Nothing matches “{filter}”.
          </p>
        ) : (
          <ul className="space-y-4 p-4">
            {tables.map((table) => (
              <li key={table.table}>
                <h3 className="mb-1 font-mono text-sm font-medium">
                  {table.table}
                </h3>
                <ul className="grid grid-cols-[1fr_auto] gap-x-3 text-xs">
                  {table.columns.map((column) => (
                    <li key={column.name} className="contents">
                      <span className="truncate font-mono">{column.name}</span>
                      <span className="text-muted-foreground">
                        {column.type}
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
      </ScrollArea>
    </>
  );
}
