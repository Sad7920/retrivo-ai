"use client";

import { useEffect, useRef } from "react";

import { Supporting } from "@/components/retrivo/source-card";
import type { Citation } from "@/lib/api";
import { formatCitationMeta, formatSourceType } from "@/lib/source-format";
import { cn } from "cn";

export function SourcePanel({
  citations,
  activeIndex,
  onSelect,
}: {
  citations: Citation[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
}) {
  const activeRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const node = activeRef.current;
    if (node && typeof node.scrollIntoView === "function") {
      node.scrollIntoView({ block: "nearest" });
    }
  }, [activeIndex]);

  if (citations.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Select a citation in an answer to read the passage it came from.
      </p>
    );
  }

  const ordered = [...citations].sort((left, right) => left.index - right.index);

  return (
    <div role="radiogroup" aria-label="Citations in this answer" className="flex flex-col gap-3">
      {ordered.map((citation) => {
        const active = citation.index === activeIndex;
        return (
          <article
            key={citation.chunk_id}
            ref={active ? activeRef : undefined}
            className={cn(
              "rounded-card border bg-surface p-4 shadow-card",
              active ? "border-primary" : "border-border dark:border-border-strong"
            )}
          >
            <button
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => onSelect(citation.index)}
              className="focus-ring w-full rounded-row text-left"
            >
              <span className="block text-sm font-medium text-foreground">{citation.document_name}</span>
              <span className="mt-1 block text-xs text-muted-foreground">
                {formatSourceType(citation.source_type)}
              </span>
              <span className="text-label mt-2 block text-subtle-foreground">
                {formatCitationMeta(citation)}
              </span>
            </button>
            {citation.source_uri && (
              <a
                href={citation.source_uri}
                target="_blank"
                rel="noopener noreferrer"
                className="focus-ring mt-2 block truncate rounded-pill text-sm text-link underline-offset-4 hover:underline"
              >
                {citation.source_uri}
              </a>
            )}
            <p className="mt-3 text-sm leading-relaxed whitespace-pre-wrap text-muted-foreground">
              <Supporting>{citation.text}</Supporting>
            </p>
          </article>
        );
      })}
    </div>
  );
}
