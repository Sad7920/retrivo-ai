export const DEBUG_SORT_KEYS = [
  "vector_rank",
  "vector_score",
  "bm25_rank",
  "bm25_score",
  "fused_rank",
  "fused_score",
  "rerank_rank",
  "rerank_score",
] as const;

export type DebugSortKey = (typeof DEBUG_SORT_KEYS)[number];

export type SortDirection = "asc" | "desc";

export type DebugSortable = Record<DebugSortKey, number | null>;

/** Nulls stay last in either direction. Ties keep the original order. */
export function sortCandidates<T extends DebugSortable>(
  rows: readonly T[],
  key: DebugSortKey,
  direction: SortDirection
): T[] {
  const factor = direction === "asc" ? 1 : -1;
  return rows
    .map((row, index) => ({ row, index }))
    .sort((left, right) => {
      const a = left.row[key];
      const b = right.row[key];
      if (a == null && b == null) return left.index - right.index;
      if (a == null) return 1;
      if (b == null) return -1;
      if (a === b) return left.index - right.index;
      return a < b ? -factor : factor;
    })
    .map((item) => item.row);
}

export function defaultSortKey(
  rows: readonly { rerank_rank: number | null; fused_rank: number | null; vector_rank: number | null }[]
): DebugSortKey {
  if (rows.some((row) => row.rerank_rank != null)) return "rerank_rank";
  if (rows.some((row) => row.fused_rank != null)) return "fused_rank";
  if (rows.some((row) => row.vector_rank != null)) return "vector_rank";
  return "bm25_rank";
}

/** Ranks read best-first. Scores read highest-first. */
export function initialDirection(key: DebugSortKey): SortDirection {
  return key.endsWith("_score") ? "desc" : "asc";
}
