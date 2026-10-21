import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Citation } from "@/lib/api";

import { SourcePanel } from "./source-panel";

const pdf: Citation = {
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

const web: Citation = {
  index: 2,
  chunk_id: "chunk-2",
  document_id: "doc-2",
  document_name: "react.dev",
  source_type: "web",
  page_start: null,
  page_end: null,
  heading_path: ["Learn", "Describing the UI"],
  paragraph_start: 1,
  paragraph_end: 3,
  text: "React lets you build user interfaces.",
  source_uri: "https://react.dev/learn",
  vector_score: null,
  vector_rank: null,
  bm25_score: null,
  bm25_rank: null,
  fused_score: null,
  rerank_score: null,
  rerank_rank: null,
};

describe("SourcePanel", () => {
  it("shows the document, page, paragraph, and highlighted chunk", () => {
    render(<SourcePanel citations={[pdf]} activeIndex={1} onSelect={() => {}} />);

    expect(screen.getByText("Rebate guide")).toBeVisible();
    expect(screen.getByText("PDF")).toBeVisible();
    expect(screen.getByText("PAGE 4 · PARAGRAPH 2")).toBeVisible();
    const passage = screen.getByText("The rebate is 30 percent.");
    expect(passage.tagName).toBe("MARK");
    expect(passage).toHaveClass("bg-citation");
    expect(screen.getByRole("radio", { name: /Rebate guide/ })).toHaveAttribute("aria-checked", "true");
  });

  it("links a web source and shows its heading path", () => {
    render(<SourcePanel citations={[web]} activeIndex={null} onSelect={() => {}} />);

    expect(screen.getByText("SECTION Learn › Describing the UI · PARAGRAPH 1–3")).toBeVisible();
    const link = screen.getByRole("link", { name: "https://react.dev/learn" });
    expect(link).toHaveAttribute("href", "https://react.dev/learn");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });
});
