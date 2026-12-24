import { SqlResultCard } from "@/components/results/SqlResultCard";
import type { SQLResult } from "@/types/api";

interface DataViewProps {
  results: SQLResult[];
}

export function DataView({ results }: DataViewProps) {
  return (
    <div className="space-y-3 p-4">
      {results.map((result, i) => (
        <SqlResultCard key={`${i}-${result.task}`} result={result} />
      ))}
    </div>
  );
}
