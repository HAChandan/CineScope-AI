import { useEffect, type ReactNode } from "react";

import { Header } from "@/components/layout/Header";
import { Sidebar } from "@/components/layout/Sidebar";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/components/ui/sheet";
import { useShortcuts } from "@/hooks/useShortcuts";
import { cn } from "@/lib/utils";
import { useUiStore } from "@/store/uiStore";

interface AppShellProps {
  title: string;
  chat: ReactNode;
  insights: ReactNode;
  /** Overlays such as dialogs. */
  children?: ReactNode;
}

/**
 * Sidebar | chat | insights panel (docs/FRONTEND_PLAN.md Section 3).
 * Below 1024px (`lg`) the sidebar is a sheet opened from the header, and the chat and the
 * insights panel share the screen through the header's "Chat | Results" switch.
 */
export function AppShell({ title, chat, insights, children }: AppShellProps) {
  const sidebarCollapsed = useUiStore((s) => s.sidebarCollapsed);
  const mobileSidebarOpen = useUiStore((s) => s.mobileSidebarOpen);
  const setMobileSidebarOpen = useUiStore((s) => s.setMobileSidebarOpen);
  const mobileView = useUiStore((s) => s.mobileView);
  const showResults = mobileView === "results";
  useShortcuts();

  useEffect(() => {
    document.title =
      title === "New chat" ? "CineScope AI" : `${title} · CineScope AI`;
  }, [title]);

  return (
    <div className="flex h-svh overflow-hidden bg-background text-foreground">
      {!sidebarCollapsed && (
        <aside
          aria-label="Conversations"
          className="hidden w-[260px] shrink-0 flex-col border-r bg-sidebar text-sidebar-foreground lg:flex"
        >
          <Sidebar />
        </aside>
      )}

      <Sheet open={mobileSidebarOpen} onOpenChange={setMobileSidebarOpen}>
        <SheetContent side="left" className="w-[280px] gap-0 p-0 lg:hidden">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SheetDescription className="sr-only">
            Conversations and settings
          </SheetDescription>
          <Sidebar onNavigate={() => setMobileSidebarOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <Header title={title} />
        <div className="flex min-h-0 flex-1">
          <main
            aria-label="Chat"
            className={cn(
              "min-w-0 flex-1 flex-col",
              showResults ? "hidden lg:flex" : "flex",
            )}
          >
            {chat}
          </main>
          <aside
            aria-label="Results"
            className={cn(
              "min-h-0 min-w-0 flex-col lg:w-[400px] lg:shrink-0 lg:border-l xl:w-[480px]",
              showResults ? "flex flex-1 lg:flex-none" : "hidden lg:flex",
            )}
          >
            {insights}
          </aside>
        </div>
      </div>
      {children}
    </div>
  );
}
