import { cn } from "cn";
import type { ComponentProps } from "react";

/**
 * The inline marker that ties a sentence to a retrieved chunk. 22px pill,
 * JetBrains Mono 12px. The active state is one of the few places blue is used
 * as a fill.
 */
export function CitationChip({
  n,
  active = false,
  className,
  ...props
}: ComponentProps<"button"> & { n: number; active?: boolean }) {
  return (
    <button
      type="button"
      data-active={active || undefined}
      aria-label={`Citation ${n}`}
      className={cn(
        "inline-flex h-[22px] items-center rounded-pill border px-2 align-middle",
        "font-mono text-xs tabular-nums transition-colors",
        "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
        active
          ? "border-primary bg-primary text-primary-foreground"
          : "border-primary-border bg-primary-tint text-chip-text hover:border-primary",
        className
      )}
      {...props}
    >
      {n}
    </button>
  );
}
