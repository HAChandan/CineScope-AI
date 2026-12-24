import { beforeEach, describe, expect, it } from "vitest";

import { resolveTheme } from "@/hooks/useTheme";
import { UI_STORAGE_KEY, useUiStore } from "@/store/uiStore";

describe("resolveTheme", () => {
  it('follows the system only for "system"', () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });
});

describe("uiStore", () => {
  beforeEach(() => {
    localStorage.clear();
    useUiStore.setState({
      theme: "system",
      requireApproval: false,
      sidebarCollapsed: false,
      mobileSidebarOpen: false,
      insightsTab: "report",
      mobileView: "chat",
    });
  });

  it("persists preferences but not view state", () => {
    const s = useUiStore.getState();
    s.setTheme("dark");
    s.setRequireApproval(true);
    s.toggleSidebarCollapsed();
    s.setInsightsTab("charts");
    s.setMobileView("results");
    s.setMobileSidebarOpen(true);

    const saved = JSON.parse(localStorage.getItem(UI_STORAGE_KEY) ?? "{}");
    expect(saved.state).toEqual({
      theme: "dark",
      requireApproval: true,
      sidebarCollapsed: true,
    });
  });

  it("stores the theme where the index.html pre-load script reads it", () => {
    useUiStore.getState().setTheme("light");
    const saved = JSON.parse(localStorage.getItem("cinescope-ui") ?? "{}");
    expect(saved.state.theme).toBe("light");
  });
});
