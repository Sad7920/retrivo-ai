import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { RefusalCard } from "./refusal-card";

const passage = {
  id: "chunk-1",
  document: "Rebate guide",
  locator: "PAGE 4 · PARAGRAPH 2",
  excerpt: "The rebate is 30 percent.",
};

describe("RefusalCard", () => {
  it("renders the amber insufficient-evidence card with an explanation", () => {
    render(<RefusalCard reason="no_relevant_evidence" passages={[passage]} />);

    const card = screen.getByRole("status");
    expect(card.className).toContain("bg-warning-tint");
    expect(card.className).toContain("border-warning");
    expect(card.className).not.toContain("text-error");
    expect(card.className).not.toContain("border-error");
    expect(screen.getByRole("heading", { name: "Not enough evidence to answer" })).toBeVisible();
    expect(
      screen.getByText("I don't have enough evidence in the provided documents to answer this.")
    ).toBeVisible();
    expect(screen.getByText(/relevance threshold/)).toBeVisible();
    expect(screen.getByText("related but insufficient")).toBeVisible();
    expect(card.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("explains a withdrawn draft and opens the passage", async () => {
    const user = userEvent.setup();
    const onOpenPassage = vi.fn();
    render(
      <RefusalCard reason="citation_violation" passages={[passage]} animate onOpenPassage={onOpenPassage} />
    );

    expect(screen.getByRole("status").className).toContain("refusal-in");
    expect(screen.getByText(/draft answer cited/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Rebate guide/ }));
    expect(onOpenPassage).toHaveBeenCalledWith("chunk-1");
  });

  it("explains an unknown reason with the generic sentence", () => {
    render(<RefusalCard reason="future_reason" />);
    expect(screen.getByText(/do not contain enough support/)).toBeVisible();
  });

  it("collapses the closest passages", async () => {
    const user = userEvent.setup();
    render(<RefusalCard passages={[passage]} />);

    await user.click(screen.getByRole("button", { name: "Closest passages found" }));
    expect(screen.queryByText("related but insufficient")).not.toBeInTheDocument();
    expect(screen.queryByText("The rebate is 30 percent.")).not.toBeInTheDocument();
  });
});
