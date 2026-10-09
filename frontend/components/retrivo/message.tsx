import { cn } from "cn";
import type { ReactNode } from "react";

/**
 * The asymmetry is deliberate. A question is a chat turn, so it gets a bubble.
 * An answer is a document, so it gets the full column and no container.
 */
export function UserMessage({ children }: { children: ReactNode }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[80%] rounded-[20px] bg-user-bubble px-4 py-2.5 text-sm whitespace-pre-wrap text-user-bubble-foreground">
        {children}
      </div>
    </div>
  );
}

export function AssistantMessage({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <div className={cn("text-answer text-foreground", className)}>{children}</div>;
}
