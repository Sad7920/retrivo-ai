import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Composer } from "./composer";

describe("Composer", () => {
  it("disables the field and shows a hint when no document is ready", () => {
    render(
      <Composer
        disabled
        disabledHint="Upload a document to ask a question."
        onSend={() => {}}
      />
    );

    expect(screen.getByRole("textbox", { name: "Question" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    expect(screen.getByText("Upload a document to ask a question.")).toBeVisible();
  });

  it("sends on Enter and keeps a Shift+Enter newline", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn();
    render(<Composer onSend={onSend} />);

    const field = screen.getByRole("textbox", { name: "Question" });
    await user.type(field, "line one{Shift>}{Enter}{/Shift}line two");
    expect(onSend).not.toHaveBeenCalled();

    await user.type(field, "{Enter}");
    expect(onSend).toHaveBeenCalledWith("line one\nline two");
  });
});
