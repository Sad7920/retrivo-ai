import type { AskDebug, DebugCandidate } from "@/lib/api";

import { CandidateTable } from "./debug/candidate-table";
import { DebugMetadata } from "./debug/debug-metadata";
import { TimingsBar } from "./debug/timings-bar";

export function DebugPanel({
  debug,
  onOpenCandidate,
}: {
  debug: AskDebug | null;
  onOpenCandidate: (candidate: DebugCandidate) => void;
}) {
  if (!debug) {
    return (
      <p className="text-sm text-muted-foreground">
        This message has no retrieval trace. Ask again with developer mode on, or refresh if it was
        just saved.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <TimingsBar timings={debug.timings} />
      <CandidateTable debug={debug} onOpenCandidate={onOpenCandidate} />
      <DebugMetadata debug={debug} />
    </div>
  );
}
