"use client";

import { Check, Minus } from "lucide-react";
import { useState } from "react";

import type { AskDebug, DebugCandidate } from "@/lib/api";
import { candidateLocator } from "@/lib/debug-candidate";
import {
  defaultSortKey,
  initialDirection,
  sortCandidates,
  type DebugSortKey,
  type SortDirection,
} from "@/lib/debug-sort";
import { cn } from "cn";

import { RankCell } from "./rank-cell";

type SortState = { key: DebugSortKey; direction: SortDirection };

export function CandidateTable({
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
        <table className="w-full min-w-debug-table border-collapse text-debug">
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
        "focus-ring rounded-pill px-1.5 py-0.5 font-mono text-micro tracking-wide uppercase",
        active ? "bg-muted text-foreground" : "text-subtle-foreground hover:bg-veil"
      )}
    >
      {children}
    </button>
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
