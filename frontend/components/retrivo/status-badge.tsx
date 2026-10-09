import { cn } from "cn";
import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { DocumentStatus as ApiDocumentStatus } from "@/lib/api";

/** The API reports `pending` and `parsed`. `processing` is the design-system label for the same busy state. */
export type DocumentStatus = ApiDocumentStatus | "processing";

const LABELS: Record<DocumentStatus, string> = {
  pending: "Pending",
  parsed: "Parsed",
  ready: "Ready",
  processing: "Processing",
  failed: "Failed",
};

const VARIANTS = {
  pending: "muted",
  parsed: "muted",
  ready: "success",
  processing: "muted",
  failed: "error",
} as const;

function isBusy(status: DocumentStatus): boolean {
  return status === "pending" || status === "parsed" || status === "processing";
}

/**
 * Always a glyph plus text, never colour alone, so the state survives
 * greyscale and colour-blind viewing.
 */
export function StatusBadge({
  status,
  className,
}: {
  status: DocumentStatus;
  className?: string;
}) {
  return (
    <Badge variant={VARIANTS[status]} className={cn("gap-1.5", className)}>
      {isBusy(status) ? (
        <Loader2 className="size-3 animate-spin" aria-hidden />
      ) : (
        <span
          aria-hidden
          className={cn(
            "size-1.5 rounded-pill",
            status === "ready" ? "bg-success" : "bg-error"
          )}
        />
      )}
      {LABELS[status]}
    </Badge>
  );
}
