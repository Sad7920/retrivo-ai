import { cn } from "cn";
import { Loader2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";

export type DocumentStatus = "ready" | "processing" | "failed";

const LABELS: Record<DocumentStatus, string> = {
  ready: "Ready",
  processing: "Processing",
  failed: "Failed",
};

const VARIANTS = {
  ready: "success",
  processing: "muted",
  failed: "error",
} as const;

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
      {status === "processing" ? (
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
