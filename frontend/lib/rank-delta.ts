export type RankDirection = "up" | "down" | "flat" | "none";

export type RankChange = {
  direction: RankDirection;
  /** Places moved toward or away from rank 1. Null when either stage has no rank. */
  places: number | null;
};

/**
 * Compare an earlier stage with a later one.
 * Rank 1 is the best, so a smaller later rank is an improvement.
 */
export function rankDelta(earlier: number | null, later: number | null): RankChange {
  if (earlier == null || later == null) return { direction: "none", places: null };
  const delta = earlier - later;
  if (delta > 0) return { direction: "up", places: delta };
  if (delta < 0) return { direction: "down", places: -delta };
  return { direction: "flat", places: 0 };
}
