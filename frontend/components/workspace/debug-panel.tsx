"use client";

import { ArrowDown, ArrowUp, Check, Minus } from "lucide-react";
import { useState } from "react";

import type { AskDebug, DebugCandidate } from "@/lib/api";
import { candidateLocator, formatScore } from "@/lib/debug-candidate";
import {
  defaultSortKey,
  initialDirection,
  sortCandidates,
  type DebugSortKey,
  type SortDirection,
} from "@/lib/debug-sort";
import { rankDelta } from "@/lib/rank-delta";
import { cn } from "cn";

type StageKind = "vector" | "bm25" | "fused" | "rerank" | "muted";

const TIMINGS = [
  { key: "embed_ms", label: "Embed", kind: "muted", bar: "bg-timing-1" },
  { key: "vector_ms", label: "Vector", kind: "vector", bar: "bg-timing-2" },
  { key: "bm25_ms", label: "BM25", kind: "bm25", bar: "bg-timing-3" },
  { key: "fusion_ms", label: "Fused", kind: "fused", bar: "bg-timing-4" },
  { key: "rerank_ms", label: "Rerank", kind: "rerank", bar: "bg-primary" },
  { key: "llm_ms", label: "LLM", kind: "muted", bar: "bg-timing-5" },
] as const;

type SortState = { key: DebugSortKey; direction: SortDirection };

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
      <Metadata debug={debug} />
    </div>
  );
}

function TimingsBar({ timings }: { timings: AskDebug["timings"] }) {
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
            <span className="font-mono text-xs tabular-nums text-foreground">{stage.ms} ms</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function CandidateTable({
  debug,
  onOpenCandidate,
}: {
  debug: AskDebug;
  onOpenCandidate: (candidate: DebugCandidate) => void;
}) {
  const [sort, setSort] = useState<SortState>(() => ({
    key: defaultSortKey(debug.candidates),
    direction: "asc",
  }));
  const [sortedDebug, setSortedDebug] = useState(debug);
  if (sortedDebug !== debug) {
    setSortedDebug(debug);
    setSort({ key: defaultSortKey(debug.candidates), direction: "asc" });
  }

  const rows = sortCandidates(debug.candidates, sort.key, sort.direction);

  function onSort(key: DebugSortKey) {
    setSort((current) => {
      if (current.key === key) {
        return { key, direction: current.direction === "asc" ? "desc" : "asc" };
      }
      return { key, direction: initialDirection(key) };
    });
  }

  if (rows.length === 0) {
    return <p className="text-sm text-muted-foreground">No chunks were retrieved.</p>;
  }

  return (
    <section>
      <h3 className="text-label text-subtle-foreground">Candidates</h3>
      <p className="mt-1 text-xs text-muted-foreground">
        Rank 1 is the best match. Arrows compare a stage with the previous one.
      </p>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full min-w-[680px] border-collapse text-[13px]">
          <caption className="sr-only">
            Retrieval candidates with vector, BM25, fused, and re-rank scores
          </caption>
          <thead>
            <tr className="border-b border-border text-left">
              <th scope="col" className="py-2 pr-3 font-medium text-muted-foreground">
                Document
              </th>
              <SortableHead label="Vector" rankKey="vector_rank" scoreKey="vector_score" sort={sort} onSort={onSort} />
              <SortableHead label="BM25" rankKey="bm25_rank" scoreKey="bm25_score" sort={sort} onSort={onSort} />
              <SortableHead label="Fused" rankKey="fused_rank" scoreKey="fused_score" sort={sort} onSort={onSort} />
              <SortableHead label="Rerank" rankKey="rerank_rank" scoreKey="rerank_score" sort={sort} onSort={onSort} />
              <th scope="col" className="py-2 pl-3 text-right font-medium text-muted-foreground">
                Used
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((candidate) => (
              <tr key={candidate.chunk_id} className="border-b border-border align-top">
                <th scope="row" className="py-2 pr-3 text-left font-normal">
                  <button
                    type="button"
                    onClick={() => onOpenCandidate(candidate)}
                    className="focus-ring rounded-row text-left"
                  >
                    <span className="block font-medium text-foreground">{candidate.document_name}</span>
                    <span className="text-label mt-0.5 block text-subtle-foreground">
                      {candidateLocator(candidate)}
                    </span>
                    <span className="mt-1 block text-xs text-muted-foreground">{candidate.snippet}</span>
                  </button>
                </th>
                <RankCell rank={candidate.vector_rank} score={candidate.vector_score} earlier={null} />
                <RankCell
                  rank={candidate.bm25_rank}
                  score={candidate.bm25_score}
                  earlier={candidate.vector_rank}
                />
                <RankCell
                  rank={candidate.fused_rank}
                  score={candidate.fused_score}
                  earlier={candidate.bm25_rank ?? candidate.vector_rank}
                />
                <RankCell
                  rank={candidate.rerank_rank}
                  score={candidate.rerank_score}
                  earlier={candidate.fused_rank ?? candidate.bm25_rank ?? candidate.vector_rank}
                />
                <td className="py-2 pl-3 text-right">
                  <UsedIndicator used={candidate.used_in_context} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Metadata({ debug }: { debug: AskDebug }) {
  const usage = debug.token_usage;
  const tokens =
    usage == null
      ? "—"
      : `${usage.prompt_tokens ?? "—"} prompt · ${usage.completion_tokens ?? "—"} completion`;
  const status =
    debug.status === "answered"
      ? "Answered"
      : `Refused${debug.refusal_reason ? ` · ${debug.refusal_reason.replaceAll("_", " ")}` : ""}`;

  return (
    <section>
      <h3 className="text-label text-subtle-foreground">Request</h3>
      <dl className="mt-2 grid grid-cols-1 gap-x-4 gap-y-2 sm:grid-cols-2">
        <Meta term="Prompt" value={debug.prompt_ref} mono />
        <Meta term="Model" value={debug.model ?? "—"} mono />
        <Meta term="Tokens" value={tokens} mono />
        <Meta term="Mode" value={debug.mode} />
        <Meta term="Status" value={status} />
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

function SortableHead({
  label,
  rankKey,
  scoreKey,
  sort,
  onSort,
}: {
  label: string;
  rankKey: DebugSortKey;
  scoreKey: DebugSortKey;
  sort: SortState;
  onSort: (key: DebugSortKey) => void;
}) {
  const active = sort.key === rankKey || sort.key === scoreKey ? sort : null;
  return (
    <th
      scope="col"
      aria-sort={active == null ? "none" : active.direction === "asc" ? "ascending" : "descending"}
      className="px-2 py-2 text-right"
    >
      <span className="text-label text-subtle-foreground">{label}</span>
      <span className="mt-1 flex justify-end gap-1">
        <SortButton column={rankKey} sort={sort} onSort={onSort}>
          Rank
        </SortButton>
        <SortButton column={scoreKey} sort={sort} onSort={onSort}>
          Score
        </SortButton>
      </span>
    </th>
  );
}

function SortButton({
  column,
  sort,
  onSort,
  children,
}: {
  column: DebugSortKey;
  sort: SortState;
  onSort: (key: DebugSortKey) => void;
  children: string;
}) {
  const active = sort.key === column;
  return (
    <button
      type="button"
      onClick={() => onSort(column)}
      aria-label={`Sort by ${column.replaceAll("_", " ")}${active ? `, ${sort.direction === "asc" ? "ascending" : "descending"}` : ""}`}
      className={cn(
        "focus-ring rounded-pill px-1.5 py-0.5 font-mono text-[11px] tracking-wide uppercase",
        active ? "bg-muted text-foreground" : "text-subtle-foreground hover:bg-veil"
      )}
    >
      {children}
    </button>
  );
}

function RankCell({
  rank,
  score,
  earlier,
}: {
  rank: number | null;
  score: number | null;
  earlier: number | null;
}) {
  return (
    <td className="px-2 py-2 text-right">
      <span className="block font-mono text-xs tabular-nums text-foreground">{rank ?? "—"}</span>
      <span className="mt-0.5 block font-mono text-[11px] tabular-nums text-muted-foreground">
        {formatScore(score)}
      </span>
      <RankArrow earlier={earlier} later={rank} />
    </td>
  );
}

function RankArrow({ earlier, later }: { earlier: number | null; later: number | null }) {
  const change = rankDelta(earlier, later);
  if (change.direction === "none") return null;
  if (change.direction === "flat") {
    return (
      <span className="mt-0.5 inline-flex items-center font-mono text-[11px] text-muted-foreground">
        <Minus className="size-3" aria-hidden />
        <span className="sr-only">Same rank</span>
      </span>
    );
  }
  const improved = change.direction === "up";
  const label = improved
    ? `Up ${change.places} from rank ${earlier}`
    : `Down ${change.places} from rank ${earlier}`;
  return (
    <span
      className={cn(
        "mt-0.5 inline-flex items-center gap-0.5 font-mono text-[11px] tabular-nums",
        improved ? "text-success" : "text-muted-foreground"
      )}
    >
      {improved ? <ArrowUp className="size-3" aria-hidden /> : <ArrowDown className="size-3" aria-hidden />}
      {change.places}
      <span className="sr-only">{label}</span>
    </span>
  );
}

function UsedIndicator({ used }: { used: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", used ? "text-foreground" : "text-muted-foreground")}>
      {used ? <Check className="size-3.5" aria-hidden /> : <Minus className="size-3.5" aria-hidden />}
      {used ? "In answer" : "Not used"}
    </span>
  );
}

function StageTag({ kind, children }: { kind: StageKind; children: string }) {
  return (
    <span
      className={cn(
        "text-label rounded-pill px-1.5 py-0.5",
        kind === "vector" && "bg-primary-tint text-chip-text",
        kind === "bm25" && "bg-muted text-muted-foreground",
        kind === "fused" && "border border-border-strong bg-muted text-foreground",
        kind === "rerank" && "bg-primary text-primary-foreground",
        kind === "muted" && "border border-border text-muted-foreground"
      )}
    >
      {children}
    </span>
  );
}
