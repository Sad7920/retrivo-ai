import type { AskDebug } from "@/lib/api";
import { formatDebugStatus, formatScore, formatTokenUsage } from "@/lib/debug-candidate";
import { cn } from "cn";

export function DebugMetadata({ debug }: { debug: AskDebug }) {
  return (
    <section>
      <h3 className="text-label text-subtle-foreground">Request</h3>
      <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-2 sm:grid-cols-2">
        <Meta term="Prompt" value={debug.prompt_ref} mono />
        <Meta term="Model" value={debug.model ?? "—"} mono />
        <Meta term="Tokens" value={formatTokenUsage(debug.token_usage)} mono />
        <Meta term="Mode" value={debug.mode} />
        <Meta term="Status" value={formatDebugStatus(debug.status, debug.refusal_reason)} />
        <Meta term="Depth" value={String(debug.thresholds.k)} mono />
        <Meta term="Re-rank" value={debug.thresholds.rerank ? "On" : "Off"} />
        <Meta term="Refusal threshold" value={formatScore(debug.thresholds.refusal_min_score)} mono />
      </dl>
    </section>
  );
}

function Meta({ term, value, mono = false }: { term: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <dt className="text-label text-subtle-foreground">{term}</dt>
      <dd className={cn("mt-0.5 truncate text-sm text-foreground", mono && "font-mono text-xs tabular-nums")}>
        {value}
      </dd>
    </div>
  );
}
