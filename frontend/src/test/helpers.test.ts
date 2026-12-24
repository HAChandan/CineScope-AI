import { describe, expect, it } from "vitest";

import { titleFromMessage } from "@/api/threads";
import { guessQuestionKind } from "@/lib/questionKind";
import { firstParagraph } from "@/lib/report";
import { groupThreadsByDate } from "@/lib/threadGroups";
import type { ThreadSummary } from "@/types/api";

const thread = (id: string, updated: string): ThreadSummary => ({
  thread_id: id,
  title: id,
  created_at: updated,
  updated_at: updated,
});

describe("groupThreadsByDate", () => {
  it("groups newest first into Today / Yesterday / Previous 7 days / Older", () => {
    const now = new Date(2026, 11, 18, 15, 0);
    const groups = groupThreadsByDate(
      [
        thread("old", new Date(2026, 10, 1).toISOString()),
        thread("today-early", new Date(2026, 11, 18, 9).toISOString()),
        thread("yesterday", new Date(2026, 11, 17, 23).toISOString()),
        thread("week", new Date(2026, 11, 12).toISOString()),
        thread("today-late", new Date(2026, 11, 18, 14).toISOString()),
      ],
      now,
    );
    expect(
      groups.map((g) => [g.label, g.threads.map((t) => t.thread_id)]),
    ).toEqual([
      ["Today", ["today-late", "today-early"]],
      ["Yesterday", ["yesterday"]],
      ["Previous 7 days", ["week"]],
      ["Older", ["old"]],
    ]);
  });

  it("returns no groups for no threads", () => {
    expect(groupThreadsByDate([])).toEqual([]);
  });
});

describe("guessQuestionKind", () => {
  it("labels the backend suggested questions sensibly", () => {
    expect(
      guessQuestionKind("Top 10 most rented films and their total revenue"),
    ).toBe("database");
    expect(
      guessQuestionKind(
        "What are the current trends in the movie streaming industry?",
      ),
    ).toBe("web");
    expect(
      guessQuestionKind(
        "Which film categories earn the most revenue, and are those genres trending in streaming today?",
      ),
    ).toBe("combined");
  });
});

describe("firstParagraph", () => {
  it("skips headings and returns the first prose paragraph", () => {
    const report =
      "## Summary\n\nStore 2 earned **$30,683** in total.\n\n## Details\n\nMore.";
    expect(firstParagraph(report)).toBe("Store 2 earned **$30,683** in total.");
  });

  it("handles a heading directly above the paragraph and empty reports", () => {
    expect(firstParagraph("# Title\nFirst line.\n\nSecond.")).toBe(
      "First line.",
    );
    expect(firstParagraph("")).toBe("");
  });
});

describe("titleFromMessage", () => {
  it("keeps short first lines and cuts long ones at 60 characters", () => {
    expect(titleFromMessage("  Revenue per store?\nAnd by month  ")).toBe(
      "Revenue per store?",
    );
    const long = "x".repeat(80);
    const title = titleFromMessage(long);
    expect(title).toHaveLength(60);
    expect(title.endsWith("…")).toBe(true);
  });
});
