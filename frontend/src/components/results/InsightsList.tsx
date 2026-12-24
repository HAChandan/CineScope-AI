import { Lightbulb } from "lucide-react";

interface InsightsListProps {
  items: string[];
}

export function InsightsList({ items }: InsightsListProps) {
  return (
    <section
      aria-labelledby="insights-heading"
      className="rounded-xl border bg-amber-500/5 p-3"
    >
      <h3
        id="insights-heading"
        className="mb-2 flex items-center gap-2 text-xs font-medium text-amber-700 dark:text-amber-400"
      >
        <Lightbulb className="size-3.5" aria-hidden />
        Key insights
      </h3>
      <ul className="list-disc space-y-1 pl-5 text-sm marker:text-amber-500">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </section>
  );
}
