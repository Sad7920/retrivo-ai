import type { ReactNode } from "react";

/**
 * A retrieved chunk shown in the Sources panel. The supporting passage is
 * wrapped in <Supporting> so the citation highlight marks exactly the words
 * the answer leaned on.
 */
export function SourceCard({
  document,
  meta,
  children,
}: {
  document: string;
  meta: string;
  children: ReactNode;
}) {
  return (
    <article className="rounded-card border border-border bg-surface p-4 shadow-card dark:border-border-strong">
      <h4 className="text-sm font-medium text-foreground">{document}</h4>
      <p className="text-label mt-1 text-subtle-foreground">{meta}</p>
      <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{children}</p>
    </article>
  );
}

export function Supporting({ children }: { children: ReactNode }) {
  return <mark className="bg-citation text-foreground">{children}</mark>;
}
