import {
  Clapperboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";

import { HealthIndicator } from "@/components/layout/HealthIndicator";
import { SchemaExplorer } from "@/components/layout/SchemaExplorer";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { useUiStore, type MobileView } from "@/store/uiStore";

const VIEWS: { value: MobileView; label: string }[] = [
  { value: "chat", label: "Chat" },
  { value: "results", label: "Results" },
];

interface HeaderProps {
  title: string;
}

export function Header({ title }: HeaderProps) {
  const sidebarCollapsed = useUiStore((s) => s.sidebarCollapsed);
  const toggleSidebarCollapsed = useUiStore((s) => s.toggleSidebarCollapsed);
  const setMobileSidebarOpen = useUiStore((s) => s.setMobileSidebarOpen);
  const mobileView = useUiStore((s) => s.mobileView);
  const setMobileView = useUiStore((s) => s.setMobileView);
  const sidebarLabel = sidebarCollapsed ? "Show sidebar" : "Hide sidebar";

  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b px-3">
      <Button
        variant="ghost"
        size="icon"
        className="lg:hidden"
        aria-label="Open menu"
        onClick={() => setMobileSidebarOpen(true)}
      >
        <Menu aria-hidden />
      </Button>

      <Tooltip>
        <TooltipTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="hidden lg:inline-flex"
            aria-label={sidebarLabel}
            aria-pressed={!sidebarCollapsed}
            onClick={toggleSidebarCollapsed}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen aria-hidden />
            ) : (
              <PanelLeftClose aria-hidden />
            )}
          </Button>
        </TooltipTrigger>
        <TooltipContent>{sidebarLabel}</TooltipContent>
      </Tooltip>

      {sidebarCollapsed && (
        <Clapperboard
          className="hidden size-4 text-violet-600 lg:block"
          aria-hidden
        />
      )}
      <h1 className="min-w-0 flex-1 truncate text-sm font-medium">{title}</h1>

      <HealthIndicator />
      <SchemaExplorer />
      {/* A segmented switch, not tabs: both "panels" are the page's own columns. */}
      <div
        role="group"
        aria-label="Show"
        className="inline-flex rounded-lg bg-muted p-[3px] lg:hidden"
      >
        {VIEWS.map(({ value, label }) => (
          <button
            key={value}
            type="button"
            aria-pressed={mobileView === value}
            onClick={() => setMobileView(value)}
            className={cn(
              "rounded-md px-2.5 py-1 text-sm font-medium text-foreground/80 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring/50",
              mobileView === value &&
                "bg-background text-foreground shadow-sm dark:bg-input/30",
            )}
          >
            {label}
          </button>
        ))}
      </div>
    </header>
  );
}
