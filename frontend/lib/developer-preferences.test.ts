import { describe, expect, it } from "vitest";

import {
  DEFAULT_FINAL_K,
  DEFAULT_RETRIEVAL_SETTINGS,
  FINAL_K_MAX,
  FINAL_K_MIN,
  clampFinalK,
  parseRetrievalSettings,
} from "./developer-preferences";

describe("clampFinalK", () => {
  it("keeps an in-range integer and rounds", () => {
    expect(clampFinalK(8)).toBe(8);
    expect(clampFinalK(4.6)).toBe(5);
  });

  it("clamps to the ask depth bounds and replaces non-finite values", () => {
    expect(clampFinalK(0)).toBe(FINAL_K_MIN);
    expect(clampFinalK(99)).toBe(FINAL_K_MAX);
    expect(clampFinalK(Number.NaN)).toBe(DEFAULT_FINAL_K);
  });
});

describe("parseRetrievalSettings", () => {
  it("reads a stored object", () => {
    expect(parseRetrievalSettings({ mode: "bm25", rerank: false, k: 3 })).toEqual({
      mode: "bm25",
      rerank: false,
      k: 3,
    });
  });

  it("falls back field by field when the stored value is unusable", () => {
    expect(parseRetrievalSettings(null)).toEqual(DEFAULT_RETRIEVAL_SETTINGS);
    expect(parseRetrievalSettings({ mode: "keyword", rerank: "yes", k: "5" })).toEqual(
      DEFAULT_RETRIEVAL_SETTINGS
    );
  });
});
