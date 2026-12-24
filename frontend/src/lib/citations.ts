import type { Source } from "@/types/api";

export const CITATION_HREF_PREFIX = "#cite-";

// [n] that is not already a link ("[1](...)") or a reference definition ("[1]: ...").
const CITATION = /(?<!\\)\[(\d{1,3})\](?![(:])/g;
// Fenced code blocks and inline code are left untouched.
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/g;

/**
 * Turns citation markers like `[1]` into markdown links to `#cite-1`, which the report's
 * link renderer swaps for the real source URL. Numbers with no matching source stay as text.
 */
export function linkCitations(markdown: string, sources: Source[]): string {
  return markdown
    .split(CODE)
    .map((part, i) =>
      i % 2 === 1
        ? part
        : part.replace(CITATION, (match, n: string) => {
            const index = Number(n);
            return index >= 1 && index <= sources.length
              ? `[\\[${index}\\]](${CITATION_HREF_PREFIX}${index})`
              : match;
          }),
    )
    .join("");
}

/** `#cite-3` → the 3rd source, or null. */
export function sourceForHref(
  href: string | undefined,
  sources: Source[],
): Source | null {
  if (!href?.startsWith(CITATION_HREF_PREFIX)) return null;
  const index = Number(href.slice(CITATION_HREF_PREFIX.length));
  return Number.isInteger(index) ? (sources[index - 1] ?? null) : null;
}
