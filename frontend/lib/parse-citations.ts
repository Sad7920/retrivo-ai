export type TextSegment = { type: "text"; text: string };
export type CitationSegment = { type: "citation"; indexes: number[] };
export type Segment = TextSegment | CitationSegment;

// [1], [1][2] (two markers), and [1, 2] (one marker, several indexes).
const MARKER = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

/** Split answer text into prose and the citation markers embedded in it. */
export function parseCitations(text: string): Segment[] {
  const segments: Segment[] = [];
  let cursor = 0;

  for (const match of text.matchAll(MARKER)) {
    const start = match.index ?? 0;
    if (start > cursor) {
      segments.push({ type: "text", text: text.slice(cursor, start) });
    }
    const indexes = match[1].split(",").map((part) => Number(part.trim()));
    segments.push({ type: "citation", indexes });
    cursor = start + match[0].length;
  }

  if (cursor < text.length) {
    segments.push({ type: "text", text: text.slice(cursor) });
  }

  return segments;
}
