import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CitationChip } from "./citation-chip";

describe("CitationChip", () => {
  it("renders the citation number as a tinted chip", () => {
    render(<CitationChip n={2} />);
    const chip = screen.getByRole("button", { name: "Citation 2" });
    expect(chip).toHaveTextContent("2");
    expect(chip).toHaveClass("bg-primary-tint", "text-chip-text", "font-mono");
    expect(chip).not.toHaveClass("bg-primary");
  });

  it("fills the active chip with the primary colour", () => {
    render(<CitationChip n={2} active />);
    const chip = screen.getByRole("button", { name: "Citation 2" });
    expect(chip).toHaveClass("bg-primary", "text-primary-foreground");
    expect(chip).toHaveAttribute("data-active", "true");
  });
});
