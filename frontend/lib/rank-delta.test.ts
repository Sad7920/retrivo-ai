import { describe, expect, it } from "vitest";

import { rankDelta } from "./rank-delta";

describe("rankDelta", () => {
  it("treats a move from fused 9 to rerank 1 as an improvement of 8", () => {
    expect(rankDelta(9, 1)).toEqual({ direction: "up", places: 8 });
  });

  it("treats a worse rank as a downward move", () => {
    expect(rankDelta(1, 4)).toEqual({ direction: "down", places: 3 });
  });

  it("reports a tie as flat", () => {
    expect(rankDelta(3, 3)).toEqual({ direction: "flat", places: 0 });
  });

  it("reports nothing when either stage missed the chunk", () => {
    expect(rankDelta(null, 1)).toEqual({ direction: "none", places: null });
    expect(rankDelta(2, null)).toEqual({ direction: "none", places: null });
  });
});
