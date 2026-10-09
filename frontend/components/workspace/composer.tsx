"use client";

import { ArrowUp } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";

const MAX_QUESTION_CHARS = 4000;

export function Composer({
  disabled = false,
  disabledHint,
  pending = false,
  onSend,
}: {
  disabled?: boolean;
  disabledHint?: string;
  pending?: boolean;
  onSend: (question: string) => void;
}) {
  const [value, setValue] = useState("");
  const fieldRef = useRef<HTMLTextAreaElement>(null);
  const hintId = disabled && disabledHint ? "composer-hint" : undefined;
  const canSend = !disabled && !pending && value.trim().length > 0;

  function submit() {
    const question = value.trim();
    if (!question || disabled || pending) return;
    onSend(question);
    setValue("");
    const field = fieldRef.current;
    if (field) field.style.height = "auto";
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="shrink-0 pb-4"
    >
      <div className="rounded-card border border-border bg-surface shadow-card focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-primary dark:border-border-strong">
        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <div className="flex items-end gap-2 p-2">
          <textarea
            id="question"
            ref={fieldRef}
            rows={1}
            value={value}
            maxLength={MAX_QUESTION_CHARS}
            disabled={disabled || pending}
            aria-describedby={hintId}
            placeholder="Ask a question about these documents"
            onChange={(event) => {
              setValue(event.target.value);
              resize(event.target);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
            className="max-h-40 min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-foreground outline-none placeholder:text-subtle-foreground disabled:cursor-not-allowed disabled:opacity-50"
          />
          <Button type="submit" size="icon" aria-label="Send" disabled={!canSend} aria-busy={pending}>
            <ArrowUp aria-hidden />
          </Button>
        </div>
      </div>
      {hintId && (
        <p id={hintId} className="mt-2 text-center text-xs text-subtle-foreground">
          {disabledHint}
        </p>
      )}
    </form>
  );
}

function resize(element: HTMLTextAreaElement) {
  element.style.height = "auto";
  element.style.height = `${Math.min(element.scrollHeight, 160)}px`;
}
