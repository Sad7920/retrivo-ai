import { CircleAlert } from "lucide-react";

export const REFUSAL_MESSAGE =
  "I could not find enough supporting evidence in this workspace to answer that question. Rather than guess, here are the passages that came closest.";

export type ClosestPassage = {
  document: string;
  locator: string;
  excerpt: string;
};

/**
 * Insufficient evidence is a successful outcome, not an error. Amber, never
 * red, and never a toast.
 */
export function RefusalCard({ passages = [] }: { passages?: ClosestPassage[] }) {
  return (
    <section className="rounded-card border border-warning-border bg-warning-tint p-4">
      <div className="flex items-start gap-3">
        <CircleAlert className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden />
        <div className="min-w-0 flex-1">
          <h3 className="text-[18px] leading-snug font-medium text-foreground">
            Not enough evidence to answer
          </h3>
          <p className="mt-1.5 text-answer text-muted-foreground">{REFUSAL_MESSAGE}</p>

          {passages.length > 0 && (
            <div className="mt-4">
              <p className="text-label text-muted-foreground">
                Closest passages <span className="normal-case">— related but insufficient</span>
              </p>
              <ul className="mt-2 flex flex-col gap-2">
                {passages.map((passage) => (
                  <li
                    key={`${passage.document}-${passage.locator}`}
                    className="rounded-row border border-warning-border/60 bg-surface p-3"
                  >
                    <p className="text-sm font-medium text-foreground">{passage.document}</p>
                    <p className="text-label mt-0.5 text-subtle-foreground">{passage.locator}</p>
                    <p className="mt-1.5 text-sm text-muted-foreground">{passage.excerpt}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
