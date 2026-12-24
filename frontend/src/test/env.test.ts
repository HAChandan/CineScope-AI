import { describe, expect, it } from "vitest";

import { AGENT_ORDER, AGENTS } from "@/lib/agents";
import { apiBaseUrl } from "@/lib/env";

describe("env", () => {
  it("builds the API base URL from VITE_API_URL", () => {
    expect(apiBaseUrl).toMatch(/^https?:\/\/.+\/api$/);
    expect(apiBaseUrl).not.toMatch(/\/\/api$/);
  });
});

describe("agents", () => {
  it("has one identity per agent key, in display order", () => {
    expect(AGENT_ORDER).toHaveLength(6);
    for (const key of AGENT_ORDER) expect(AGENTS[key].key).toBe(key);
  });
});
