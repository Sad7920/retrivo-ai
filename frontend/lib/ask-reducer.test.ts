import { describe, expect, it } from "vitest";

import { reduceAskEvent, type AssistantTurn } from "./ask-reducer";
import type { Citation, RetrievedSource } from "./api";
import { INSUFFICIENT_EVIDENCE } from "./source-format";

const citation: Citation = {
  index: 1,
  chunk_id: "chunk-1",
  document_id: "doc-1",
  document_name: "Rebate guide",
  source_type: "pdf",
  page_start: 4,
  page_end: 4,
  heading_path: [],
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
  vector_ms: 1,
  bm25_ms: 1,
  fusion_ms: 0,
  rerank_ms: 0,
  llm_ms: 0,
};

const chunk: RetrievedSource = { ...citation, score: 0.8 };

const empty: AssistantTurn = {
  content: "",
  citations: [],
  closest: [],
  searching: false,
  failedMessage: null,
  refused: false,
  refusalReason: null,
  debug: null,
  retracted: false,
  messageId: null,
};

describe("reduceAskEvent", () => {
  it("keeps the closest chunks and stays in the searching state after retrieval", () => {
    expect(reduceAskEvent(empty, { event: "retrieval", data: { conversation_id: "c1", query: "q", chunks: [chunk] } })).toEqual({
      ...empty,
      closest: [chunk],
      searching: true,
    });
  });

  it("appends token text and leaves the searching state", () => {
    const searching = { ...empty, searching: true, closest: [chunk] };
    expect(reduceAskEvent(searching, { event: "token", data: { text: "The rebate" } })).toEqual({
      ...searching,
      content: "The rebate",
      searching: false,
    });
  });

  it("stores citations without touching the answer text", () => {
    const started = { ...empty, content: "The rebate is 30%." };
    expect(reduceAskEvent(started, { event: "citations", data: { citations: [citation] } }).citations).toEqual([
      citation,
    ]);
  });

  it("records an error and clears the searching state", () => {
    const next = reduceAskEvent(
      { ...empty, searching: true },
      { event: "error", data: { message: "The model failed." } }
    );
    expect(next.searching).toBe(false);
    expect(next.failedMessage).toBe("The model failed.");
  });

  it("leaves an answered turn untouched when the stream is done", () => {
    const turn = { ...empty, content: "Done.", messageId: "m1" };
    const event = {
      event: "done" as const,
      data: {
        conversation_id: "c1",
        message_id: "m1",
        latency_ms: 12,
        usage: null,
        model: null,
        retrieval_trace: trace,
        status: "answered" as const,
        refusal_reason: null,
        prompt_version: "v1",
      },
    };
    expect(reduceAskEvent(turn, event)).toBe(turn);
  });

  it("replaces streamed text when the server retracts a refusal", () => {
    const streamed = { ...empty, content: "Canberra is the capital.", closest: [chunk] };
    const next = reduceAskEvent(streamed, {
      event: "retract",
      data: {
        text: INSUFFICIENT_EVIDENCE,
        refusal_reason: "citation_violation",
      },
    });
    expect(next.content).toBe(INSUFFICIENT_EVIDENCE);
    expect(next.refused).toBe(true);
    expect(next.refusalReason).toBe("citation_violation");
    expect(next.retracted).toBe(true);
    expect(next.citations).toEqual([]);
    expect(next.closest).toEqual([chunk]);
  });

  it("stores a debug payload and marks a gate refusal when the stream is done", () => {
    const debug = {
      mode: "hybrid" as const,
      timings: { embed_ms: 1, vector_ms: 1, bm25_ms: 1, fusion_ms: 1, rerank_ms: 0, llm_ms: 0 },
      candidates: [],
      prompt_ref: "answer@v1",
      model: null,
      token_usage: null,
      status: "refused" as const,
      refusal_reason: "no_relevant_evidence" as const,
      thresholds: { refusal_min_score: 0.15, citation_uncited_max_share: 0, k: 5, rerank: false },
    };
    const next = reduceAskEvent(empty, {
      event: "done",
      data: {
        conversation_id: "c1",
        message_id: "m1",
        latency_ms: 4,
        usage: null,
        model: null,
        retrieval_trace: trace,
        status: "refused",
        refusal_reason: "no_relevant_evidence",
        prompt_version: "v1",
        debug,
      },
    });
    expect(next.refused).toBe(true);
    expect(next.refusalReason).toBe("no_relevant_evidence");
    expect(next.messageId).toBe("m1");
    expect(next.debug).toBe(debug);
    expect(next.retracted).toBe(false);
  });

  it("replaces streamed text once, then lets done set the final refusal", () => {
    const streamed = reduceAskEvent(empty, { event: "token", data: { text: "Canberra is the capital." } });
    const retracted = reduceAskEvent(streamed, {
      event: "retract",
      data: { text: INSUFFICIENT_EVIDENCE, refusal_reason: "citation_violation" },
    });
    const done = reduceAskEvent(retracted, {
      event: "done",
      data: {
        conversation_id: "c1",
        message_id: "m1",
        latency_ms: 8,
        usage: null,
        model: null,
        retrieval_trace: trace,
        status: "refused",
        refusal_reason: "ungrounded_claims",
        prompt_version: "v1",
      },
    });
    expect(retracted.content).toBe(INSUFFICIENT_EVIDENCE);
    expect(retracted.searching).toBe(false);
    expect(done.content).toBe(INSUFFICIENT_EVIDENCE);
    expect(done.refused).toBe(true);
    expect(done.refusalReason).toBe("ungrounded_claims");
    expect(done.retracted).toBe(true);
    expect(done.messageId).toBe("m1");
  });
});
