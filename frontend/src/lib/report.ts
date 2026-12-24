/**
 * The short answer shown in the chat: the first prose paragraph of the report
 * (headings, lists' leading markers and blank lines are skipped).
 */
export function firstParagraph(report: string): string {
  const blocks = report
    .replace(/\r\n/g, "\n")
    .split(/\n\s*\n/)
    .map((b) => b.trim())
    .filter(Boolean);
  for (const block of blocks) {
    const lines = block
      .split("\n")
      .filter((line) => !/^#{1,6}\s/.test(line.trim()));
    const text = lines.join("\n").trim();
    if (text && !/^(\||---|```)/.test(text)) return text;
  }
  return "";
}
