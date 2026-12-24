import { create } from "zustand";
import { persist } from "zustand/middleware";

export type Theme = "light" | "dark" | "system";
export type InsightsTab = "report" | "data" | "charts" | "sources";
/** Below 1024px the chat and the insights panel share the screen through two tabs. */
export type MobileView = "chat" | "results";

export const UI_STORAGE_KEY = "cinescope-ui";

interface UiState {
  theme: Theme;
  /** Ask for plan approval before agents run (sent as `require_approval`). */
  requireApproval: boolean;
  /** Desktop: the sidebar column is hidden. */
  sidebarCollapsed: boolean;
  /** Mobile: the sidebar sheet is open. */
  mobileSidebarOpen: boolean;
  insightsTab: InsightsTab;
  mobileView: MobileView;
  /** The saved turn shown in the insights panel; null = the latest (or the live run). */
  selectedTurnIndex: number | null;
  /** The user chose a results tab during the current run (stops the auto-switch to Report). */
  tabPickedByUser: boolean;
  setTheme: (theme: Theme) => void;
  setRequireApproval: (value: boolean) => void;
  toggleSidebarCollapsed: () => void;
  setMobileSidebarOpen: (open: boolean) => void;
  /** Programmatic tab change. */
  setInsightsTab: (tab: InsightsTab) => void;
  /** The user clicked a tab. */
  pickInsightsTab: (tab: InsightsTab) => void;
  selectTurn: (index: number | null) => void;
  /** A new run starts: show it, and let the Report tab auto-open again. */
  beginRunView: () => void;
  setMobileView: (view: MobileView) => void;
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      theme: "system",
      requireApproval: false,
      sidebarCollapsed: false,
      mobileSidebarOpen: false,
      insightsTab: "report",
      mobileView: "chat",
      selectedTurnIndex: null,
      tabPickedByUser: false,
      setTheme: (theme) => set({ theme }),
      setRequireApproval: (requireApproval) => set({ requireApproval }),
      toggleSidebarCollapsed: () =>
        set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setMobileSidebarOpen: (mobileSidebarOpen) => set({ mobileSidebarOpen }),
      setInsightsTab: (insightsTab) => set({ insightsTab }),
      pickInsightsTab: (insightsTab) =>
        set({ insightsTab, tabPickedByUser: true }),
      selectTurn: (selectedTurnIndex) => set({ selectedTurnIndex }),
      beginRunView: () =>
        set({ selectedTurnIndex: null, tabPickedByUser: false }),
      setMobileView: (mobileView) => set({ mobileView }),
    }),
    {
      name: UI_STORAGE_KEY,
      version: 1,
      // Only preferences survive a reload; view state starts fresh.
      partialize: (s) => ({
        theme: s.theme,
        requireApproval: s.requireApproval,
        sidebarCollapsed: s.sidebarCollapsed,
      }),
    },
  ),
);
