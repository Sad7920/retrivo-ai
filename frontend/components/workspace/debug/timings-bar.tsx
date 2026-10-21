import type { AskDebug } from "@/lib/api";
import { formatMilliseconds } from "@/lib/debug-candidate";
import { cn } from "cn";

import { StageTag, type StageKind } from "./stage-tag";

const TIMINGS = [
  { key: "embed_ms", label: "Embed", kind: "muted", bar: "bg-timing-1" },
  { key: "vector_ms", label: "Vector", kind: "vector", bar: "bg-timing-2" },
  { key: "bm25_ms", label: "BM25", kind: "bm25", bar: "bg-timing-3" },
  { key: "fusion_ms", label: "Fused", kind: "fused", bar: "bg-timing-4" },
  { key: "rerank_ms", label: "Rerank", kind: "rerank", bar: "bg-primary" },
  { key: "llm_ms", label: "LLM", kind: "muted", bar: "bg-timing-5" },
] as const satisfies readonly {
  key: keyof AskDebug["timings"];
  label: string;
  kind: StageKind;
  bar: string;
}[];

export function TimingsBar({ timings }: { timings: AskDebug["timings"] }) {
  const stages = TIMINGS.map((stage) => ({ ...stage, ms: timings[stage.key] }));
  const total = stages.reduce((sum, stage) => sum + stage.ms, 0);
  const drawn = stages.filter((stage) => stage.ms > 0);

  return (
    <section>
      <h3 className="text-label text-subtle-foreground">Timings</h3>
      <div className="mt-2 flex h-3 overflow-hidden rounded-pill border border-border" aria-hidden>
        {total === 0 ? (
          <div className="h-full w-full bg-muted" />
        ) : (
          drawn.map((stage) => (
            <div
              key={stage.key}
              className={cn("h-full", stage.bar)}
              style={{ width: `${(stage.ms / total) * 100}%` }}
            />
          ))
        )}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-2">
        {stages.map((stage) => (
          <li key={stage.key} className="flex items-center gap-1.5">
            <StageTag kind={stage.kind}>{stage.label}</StageTag>
            <span className="font-mono text-xs tabular-nums text-foreground">
              {formatMilliseconds(stage.ms)}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
