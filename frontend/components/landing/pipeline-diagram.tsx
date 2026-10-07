const STAGES = ["Parse", "Chunk", "Embed", "Retrieve", "Rerank"] as const;

/**
 * Pure CSS and inline SVG, no image. It sits inside the single inverted band,
 * so it uses the fixed `inverted-*` tokens rather than the theme tokens.
 */
export function PipelineDiagram() {
  return (
    <ol className="flex flex-wrap items-center justify-center gap-x-3 gap-y-4">
      {STAGES.map((stage) => (
        <li key={stage} className="flex items-center gap-3">
          <Stage>{stage}</Stage>
          <Arrow />
        </li>
      ))}

      <li className="flex items-center gap-3">
        <span className="text-label rounded-pill bg-primary px-3 py-1.5 text-primary-foreground">
          Answer
        </span>
        <span className="text-xs text-inverted-muted">or</span>
        {/* No tint fill here: the band is dark in both themes, so the light
            theme's near-white warning tint would read as a white pill. */}
        <span className="text-label rounded-pill border border-warning px-3 py-1.5 text-warning">
          Refuse
        </span>
      </li>
    </ol>
  );
}

function Stage({ children }: { children: React.ReactNode }) {
  return (
    <span className="text-label rounded-pill border border-inverted-border px-3 py-1.5 text-inverted-foreground">
      {children}
    </span>
  );
}

function Arrow() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 8"
      className="h-2 w-6 shrink-0 text-inverted-muted"
      fill="none"
      stroke="currentColor"
      strokeWidth="1"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M1 4h19" />
      <path d="M17 1l3 3-3 3" />
    </svg>
  );
}
