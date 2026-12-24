import { ChevronDown, ShieldCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import type { Review } from "@/store/runStore";

interface ReviewStatusProps {
  reviews: Review[];
}

/** The critic's verdict: "Reviewed ✓", or how many revisions it asked for and why. */
export function ReviewStatus({ reviews }: ReviewStatusProps) {
  if (reviews.length === 0) return null;
  const rejected = reviews.filter((r) => !r.approved);
  const approved = reviews.at(-1)?.approved ?? false;

  if (rejected.length === 0) {
    return (
      <Badge variant="secondary" className="gap-1">
        <ShieldCheck aria-hidden />
        Reviewed ✓
      </Badge>
    );
  }

  return (
    <Collapsible>
      <CollapsibleTrigger className="group/review inline-flex items-center gap-1 rounded-md text-xs outline-none focus-visible:ring-2 focus-visible:ring-ring/50">
        <Badge variant="secondary" className="gap-1">
          <ShieldCheck aria-hidden />
          Revised {rejected.length} {rejected.length === 1 ? "time" : "times"}
          {approved ? " · approved" : ""}
        </Badge>
        <ChevronDown
          className="size-3.5 text-muted-foreground transition-transform group-data-[state=open]/review:rotate-180"
          aria-hidden
        />
        <span className="sr-only">Show the critic's issues</span>
      </CollapsibleTrigger>
      <CollapsibleContent>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-muted-foreground">
          {rejected.flatMap((r) =>
            r.issues.map((issue, i) => (
              <li key={`${r.revision}-${i}`}>{issue}</li>
            )),
          )}
        </ul>
      </CollapsibleContent>
    </Collapsible>
  );
}
