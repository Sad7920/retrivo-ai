"use client";

import { CircleAlert } from "lucide-react";
import { useId, useState } from "react";

import type { RefusalReason } from "@/lib/api";
import { refusalExplanation } from "@/lib/debug-candidate";
import { INSUFFICIENT_EVIDENCE } from "@/lib/source-format";
import { cn } from "cn";

export const REFUSAL_MESSAGE = INSUFFICIENT_EVIDENCE;

export type ClosestPassage = {
  id?: string;
  document: string;
  locator: string;
  excerpt: string;
};

/**
 * Insufficient evidence is a successful outcome, not an error. Amber, never
 * red, and never a toast. `animate` fades the card in when a retract replaces
 * text that was already on screen.
 */
export function RefusalCard({
  passages = [],
  reason = null,
  animate = false,
  onOpenPassage,
}: {
  passages?: ClosestPassage[];
  reason?: RefusalReason | null;
  animate?: boolean;
  onOpenPassage?: (id: string) => void;
}) {
  const [open, setOpen] = useState(true);
  const listId = useId();

  return (
    <section
      role="status"
      className={cn(
        "rounded-card border border-warning-border bg-warning-tint p-4",
        animate && "refusal-in"
      )}
    >
      <div className="flex items-start gap-3">
        <CircleAlert className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden />
        <div className="min-w-0 flex-1">
          <h3 className="text-[18px] leading-snug font-medium text-foreground">
            Not enough evidence to answer
          </h3>
          <p className="mt-1.5 text-answer text-foreground">{REFUSAL_MESSAGE}</p>
          <p className="mt-2 text-sm text-muted-foreground">{refusalExplanation(reason)}</p>

          {passages.length > 0 && (
            <div className="mt-4">
              <button
                type="button"
                aria-expanded={open}
                aria-controls={listId}
                onClick={() => setOpen((current) => !current)}
                className="focus-ring rounded-pill text-label text-muted-foreground"
              >
                Closest passages found
              </button>
              {open && (
                <div id={listId} className="mt-2">
                  <p className="text-sm text-muted-foreground">related but insufficient</p>
                  <ul className="mt-2 flex flex-col gap-2">
                    {passages.map((passage) => {
                      const key = passage.id ?? `${passage.document}-${passage.locator}`;
                      const body = (
                        <>
                          <span className="block text-sm font-medium text-foreground">{passage.document}</span>
                          <span className="text-label mt-0.5 block text-subtle-foreground">{passage.locator}</span>
                          <span className="mt-1.5 block text-sm text-muted-foreground">{passage.excerpt}</span>
                        </>
                      );
                      return (
                        <li key={key}>
                          {onOpenPassage ? (
                            <button
                              type="button"
                              onClick={() => onOpenPassage(passage.id ?? key)}
                              className="focus-ring w-full rounded-row border border-warning-border/60 bg-surface p-3 text-left hover:bg-veil"
                            >
                              {body}
                            </button>
                          ) : (
                            <div className="rounded-row border border-warning-border/60 bg-surface p-3">{body}</div>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
