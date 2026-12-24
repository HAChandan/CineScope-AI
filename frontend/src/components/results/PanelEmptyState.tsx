import type { LucideIcon } from "lucide-react";

interface PanelEmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
}

export function PanelEmptyState({
  icon: Icon,
  title,
  description,
}: PanelEmptyStateProps) {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center">
      <span className="flex size-10 items-center justify-center rounded-xl bg-muted">
        <Icon className="size-5 text-muted-foreground" aria-hidden />
      </span>
      <p className="text-sm font-medium">{title}</p>
      <p className="max-w-64 text-xs text-muted-foreground">{description}</p>
    </div>
  );
}
