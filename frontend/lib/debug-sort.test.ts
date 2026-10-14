import { describe, expect, it } from "vitest";

import { sortCandidates, type DebugSortable } from "./debug-sort";

function row(partial: Partial<DebugSortable> & { id: string }): DebugSortable & { id: string } {
  return {
    id: partial.id,
    vector_rank: partial.vector_rank ?? null,
    vector_score: partial.vector_score ?? null,
    bm25_rank: partial.bm25_rank ?? null,
    bm25_score: partial.bm25_score ?? null,
    fused_rank: partial.fused_rank ?? null,
    fused_score: partial.fused_score ?? null,
    rerank_rank: partial.rerank_rank ?? null,
    rerank_score: partial.rerank_score ?? null,
  };
}

describe("sortCandidates", () => {
  const rows = [
    row({ id: "promoted", fused_rank: 9, rerank_rank: 1, rerank_score: 0.91, vector_score: 0.2 }),
    row({ id: "dropped", fused_rank: 1, rerank_rank: 4, rerank_score: 0.1, vector_score: 0.8 }),
    row({ id: "missing", fused_rank: 2, rerank_rank: null, rerank_score: null, vector_score: null }),
    row({ id: "tied", fused_rank: 9, rerank_rank: 1, rerank_score: 0.91, vector_score: 0.2 }),
  ];

  it("sorts re-rank ascending and leaves missing ranks last", () => {
    expect(sortCandidates(rows, "rerank_rank", "asc").map((item) => item.id)).toEqual([
      "promoted",
      "tied",
      "dropped",
      "missing",
    ]);
  });

  it("sorts scores descending and still leaves nulls last", () => {
    expect(sortCandidates(rows, "vector_score", "desc").map((item) => item.id)).toEqual([
      "dropped",
      "promoted",
      "tied",
      "missing",
    ]);
  });

  it("keeps the original order when two values tie", () => {
    const tied = sortCandidates(rows, "fused_rank", "asc").map((item) => item.id);
    expect(tied.indexOf("promoted")).toBeLessThan(tied.indexOf("tied"));
  });
});
