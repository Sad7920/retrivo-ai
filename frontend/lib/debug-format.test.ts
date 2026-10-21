import { describe, expect, it } from "vitest";

import {
  formatDebugStatus,
  formatMilliseconds,
  formatScore,
  formatTokenUsage,
  refusalExplanation,
} from "./debug-candidate";

describe("debug formatters", () => {
  it("formats scores, milliseconds, and token counts", () => {
    expect(formatScore(null)).toBe("—");
    expect(formatScore(0.91234)).toBe("0.912");
    expect(formatScore(0.00001)).toBe("1.0e-5");
    expect(formatMilliseconds(12)).toBe("12 ms");
    expect(formatTokenUsage(null)).toBe("—");
    expect(formatTokenUsage({ prompt_tokens: 10, completion_tokens: null })).toBe(
      "10 prompt · — completion"
    );
  });

  it("labels a refusal and keeps an unknown reason on the generic explanation", () => {
    expect(formatDebugStatus("answered", null)).toBe("Answered");
    expect(formatDebugStatus("refused", "citation_violation")).toBe("Refused · citation violation");
    expect(refusalExplanation("no_relevant_evidence")).toMatch(/relevance threshold/);
    expect(refusalExplanation("not_a_reason")).toMatch(/do not contain enough support/);
    expect(refusalExplanation(null)).toMatch(/do not contain enough support/);
  });
});
