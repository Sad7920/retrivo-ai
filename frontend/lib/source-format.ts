import type { Citation, WorkspaceDocument } from "./api";

/** The sentence the API stores when retrieval or the model cannot answer. */
export const INSUFFICIENT_EVIDENCE =
  "I don't have enough evidence in the provided documents to answer this.";

const REFUSAL_TEXTS = new Set([
  INSUFFICIENT_EVIDENCE,
  // Threads stored before the fixed message changed.
  "I do not have enough evidence to answer that.",
]);

export function isRefusal(text: string): boolean {
  return REFUSAL_TEXTS.has(text.trim());
}

export function formatCitationMeta(citation: Citation): string {
  const location = formatLocation(citation);
  const paragraph = `PARAGRAPH ${formatRange(citation.paragraph_start, citation.paragraph_end)}`;
  return location ? `${location} · ${paragraph}` : paragraph;
}

/** Tooltip copy: document name plus page or section. */
export function formatCitationHover(citation: Citation): string {
  if (citation.source_type === "pdf" && citation.page_start != null) {
    const pages = formatRange(citation.page_start, citation.page_end);
    const label = pages.includes("–") ? `pages ${pages}` : `page ${pages}`;
    return `${citation.document_name}, ${label}`;
  }
  if (citation.heading_path.length > 0) {
    return `${citation.document_name}, ${citation.heading_path.join(" › ")}`;
  }
  return citation.document_name;
}

export function formatSourceType(sourceType: Citation["source_type"]): string {
  if (sourceType === "pdf") return "PDF";
  if (sourceType === "markdown") return "Markdown";
  return "Web";
}

export function formatDocumentCaption(document: WorkspaceDocument): string {
  const date = formatAddedDate(document.created_at);
  if (document.source_type === "pdf" && document.page_count != null) {
    return `${plural(document.page_count, "page")} · ${date}`;
  }
  if (document.chunk_count > 0) {
    return `${plural(document.chunk_count, "chunk")} · ${date}`;
  }
  return date;
}

function formatAddedDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

function formatLocation(citation: Citation): string | null {
  if (citation.source_type === "pdf") {
    if (citation.page_start == null) return null;
    return `PAGE ${formatRange(citation.page_start, citation.page_end)}`;
  }
  if (citation.heading_path.length > 0) {
    return `SECTION ${citation.heading_path.join(" › ")}`;
  }
  if (citation.page_start != null) {
    return `PAGE ${formatRange(citation.page_start, citation.page_end)}`;
  }
  return null;
}

function formatRange(start: number, end: number | null): string {
  if (end == null || end === start) return String(start);
  return `${start}–${end}`;
}

function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}
