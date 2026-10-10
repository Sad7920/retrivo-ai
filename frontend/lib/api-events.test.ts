import { describe, expect, it } from "vitest";

import { decodeAskEvent, type Citation } from "./api";

const citation: Citation = {
  index: 1,
  chunk_id: "chunk-1",
  document_id: "doc-1",
  document_name: "Rebate guide",
  source_type: "pdf",
  page_start: 4,
  page_end: null,
  heading_path: ["Rebates"],
  paragraph_start: 2,
  paragraph_end: 2,
  text: "The rebate is 30 percent.",
  source_uri: null,
};

describe("decodeAskEvent", () => {
  it("accepts a retrieval payload that matches the API", () => {
    expect(
      decodeAskEvent("retrieval", {
        conversation_id: "c1",
        query: "rebate",
        chunks: [{ ...citation, score: 0.4 }],
      })
    ).toEqual({
      event: "retrieval",
      data: { conversation_id: "c1", query: "rebate", chunks: [{ ...citation, score: 0.4 }] },
    });
  });

  it("accepts a done payload with nullable usage", () => {
    const data = {
      conversation_id: "c1",
      message_id: "m1",
      latency_ms: 12,
      usage: { prompt_tokens: 3, completion_tokens: null },
      model: "gemini-3.8-flash",
    };
    expect(decodeAskEvent("done", data)).toEqual({ event: "done", data });
  });

  it("rejects a citation that is missing its text", () => {
    expect(() => decodeAskEvent("citations", { citations: [{ index: 1 }] })).toThrow(TypeError);
  });
});
