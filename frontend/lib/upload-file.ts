/** Matches the backend default `MAX_UPLOAD_BYTES`. */
export const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;

const ALLOWED_EXTENSION = /\.(pdf|md|markdown)$/i;

/** Client-side check before a file ever leaves the browser. */
export function validateUpload(file: File): string | null {
  if (!ALLOWED_EXTENSION.test(file.name)) {
    return "Only PDF and Markdown files can be uploaded.";
  }
  if (file.size === 0) return "That file is empty.";
  if (file.size > MAX_UPLOAD_BYTES) return "Files need to be 20 MB or smaller.";
  return null;
}

export function validatePageUrl(value: string): string | null {
  let url: URL;
  try {
    url = new URL(value.trim());
  } catch {
    return "Enter a full URL, including https://.";
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return "Only http and https links can be added.";
  }
  return null;
}
