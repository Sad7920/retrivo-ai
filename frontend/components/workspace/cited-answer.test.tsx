import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@/components/ui/tooltip";
import type { Citation } from "@/lib/api";

import { CitedAnswer } from "./cited-answer";

const rebate: Citation = {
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

function renderAnswer(text: string, onSelect = vi.fn()) {
  render(
    <TooltipProvider>
      <CitedAnswer text={text} citations={[rebate]} onSelect={onSelect} />
    </TooltipProvider>
  );
  return onSelect;
}

describe("CitedAnswer", () => {
  it("renders a marker as a citation chip", async () => {
    const user = userEvent.setup();
    const onSelect = renderAnswer("The rebate is 30% [1].");
    expect(screen.getByText(/The rebate is 30%/).closest("[aria-live]")).toHaveAttribute(
      "aria-live",
      "polite"
    );
    const chip = screen.getByRole("button", { name: "Citation 1" });
    expect(chip).toHaveTextContent("1");
    await user.click(chip);
    expect(onSelect).toHaveBeenCalledWith(1);
  });

  it("renders a grouped marker as one chip per index", () => {
    renderAnswer("See [1, 2].");
    expect(screen.getByRole("button", { name: "Citation 1" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Citation 2" })).toBeVisible();
  });

  it("shows the refusal card for the fixed insufficient-evidence message", () => {
    renderAnswer("I don't have enough evidence in the provided documents to answer this.");
    expect(screen.getByRole("heading", { name: "Not enough evidence to answer" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Citation 1" })).not.toBeInTheDocument();
  });

  it("replaces a streamed draft with the refusal card", () => {
    render(
      <TooltipProvider>
        <CitedAnswer
          text="Canberra is the capital."
          citations={[rebate]}
          refused
          retracted
          refusalReason="citation_violation"
          onSelect={vi.fn()}
        />
      </TooltipProvider>
    );
    expect(screen.getByRole("status").className).toContain("refusal-in");
    expect(screen.getByText(/draft answer cited/)).toBeVisible();
    expect(screen.queryByText("Canberra is the capital.")).not.toBeInTheDocument();
  });

  it("renders emphasis and lists instead of raw markdown", () => {
    renderAnswer("Open-sourced [1][2].\n\n* **Architecture:** grounded in the repo [1].");
    expect(screen.getByText("Architecture:").closest("strong")).not.toBeNull();
    expect(screen.getByRole("list")).toBeVisible();
    expect(screen.queryByText(/\*\*/)).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Citation 1" })).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Citation 2" })).toBeVisible();
  });
});
