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
  vector_score: null,
  vector_rank: null,
  bm25_score: null,
  bm25_rank: null,
  fused_score: null,
  rerank_score: null,
  rerank_rank: null,
};

const trace = {
  embed_ms: 1,
  vector_ms: 2,
  bm25_ms: 3,
  fusion_ms: 4,
  rerank_ms: 5,
  llm_ms: 6,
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
      retrieval_trace: trace,
      status: "answered",
      refusal_reason: null,
      prompt_version: "v1",
    };
    expect(decodeAskEvent("done", data)).toEqual({ event: "done", data });
  });

  it("keeps a retrieval trace and the prompt version on the done event", () => {
    const data = {
      conversation_id: "c1",
      message_id: "m1",
      latency_ms: 12,
      usage: null,
      model: null,
      retrieval_trace: trace,
      status: "refused",
      refusal_reason: "no_relevant_evidence",
      prompt_version: "v1",
    };
    expect(decodeAskEvent("done", data)).toEqual({ event: "done", data });
    expect(() => decodeAskEvent("done", { ...data, retrieval_trace: { ...trace, rerank_ms: -1 } })).toThrow(
      TypeError
    );
    expect(() => decodeAskEvent("done", { ...data, prompt_version: 1 })).toThrow(TypeError);
  });

  it("accepts a retract that replaces streamed text", () => {
    const data = {
      text: "I don't have enough evidence in the provided documents to answer this.",
      refusal_reason: "model_declined",
    };
    expect(decodeAskEvent("retract", data)).toEqual({ event: "retract", data });
    expect(() => decodeAskEvent("retract", { text: "x", refusal_reason: "nope" })).toThrow(TypeError);
  });

  it("rejects a citation that is missing its text", () => {
    expect(() => decodeAskEvent("citations", { citations: [{ index: 1 }] })).toThrow(TypeError);
  });
});
