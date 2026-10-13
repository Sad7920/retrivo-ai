import { describe, expect, it } from "vitest";

import { reduceAskEvent, type AssistantTurn } from "./ask-reducer";
import type { Citation, RetrievedSource } from "./api";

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
};

const chunk: RetrievedSource = { ...citation, score: 0.8 };

const empty: AssistantTurn = {
  content: "",
  citations: [],
  closest: [],
  searching: false,
  failedMessage: null,
  refused: false,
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
    const turn = { ...empty, content: "Done." };
    const event = {
      event: "done" as const,
      data: {
        conversation_id: "c1",
        message_id: "m1",
        latency_ms: 12,
        usage: null,
        model: null,
        status: "answered" as const,
        refusal_reason: null,
      },
    };
    expect(reduceAskEvent(turn, event)).toBe(turn);
  });

  it("replaces streamed text when the server retracts a refusal", () => {
    const streamed = { ...empty, content: "Canberra is the capital.", closest: [chunk] };
    const next = reduceAskEvent(streamed, {
      event: "retract",
      data: {
        text: "I don't have enough evidence in the provided documents to answer this.",
        refusal_reason: "citation_violation",
      },
    });
    expect(next.content).toBe("I don't have enough evidence in the provided documents to answer this.");
    expect(next.refused).toBe(true);
    expect(next.citations).toEqual([]);
    expect(next.closest).toEqual([chunk]);
  });
});
