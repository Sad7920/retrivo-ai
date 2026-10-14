"use client";

import { Check, Copy, Loader2, RefreshCw } from "lucide-react";
import { useState } from "react";

import { AssistantMessage } from "@/components/retrivo/message";
import { RefusalCard, type ClosestPassage } from "@/components/retrivo/refusal-card";
import { AnswerMarkdown } from "@/components/workspace/answer-markdown";
import { Button } from "@/components/ui/button";
import type { Citation, RefusalReason } from "@/lib/api";
import { INSUFFICIENT_EVIDENCE, isRefusal } from "@/lib/source-format";

const REFUSAL_COPY = INSUFFICIENT_EVIDENCE;

export function CitedAnswer({
  text,
  citations,
  passages = [],
  activeIndex = null,
  searching = false,
  failedMessage = null,
  refused = false,
  refusalReason = null,
  retracted = false,
  developerMode = false,
  onSelect,
  onRegenerate,
  onInspect,
  onOpenPassage,
}: {
  text: string;
  citations: Citation[];
  passages?: ClosestPassage[];
  activeIndex?: number | null;
  searching?: boolean;
  failedMessage?: string | null;
  refused?: boolean;
  refusalReason?: RefusalReason | null;
  retracted?: boolean;
  developerMode?: boolean;
  onSelect: (index: number) => void;
  onRegenerate?: () => void;
  onInspect?: () => void;
  onOpenPassage?: (id: string) => void;
}) {
  const showRefusal = !searching && (refused || isRefusal(text));

  return (
    <div>
      {searching && !text ? (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          Searching documents...
        </p>
      ) : showRefusal ? (
        <RefusalCard
          passages={passages}
          reason={refusalReason}
          animate={retracted}
          onOpenPassage={onOpenPassage}
        />
      ) : text ? (
        <AssistantMessage>
          <div aria-live="polite" aria-atomic="false">
            <AnswerMarkdown
              text={text}
              citations={citations}
              activeIndex={activeIndex}
              onSelect={onSelect}
            />
          </div>
        </AssistantMessage>
      ) : null}

      {failedMessage && <p className="mt-2 text-sm text-error">{failedMessage}</p>}

      {!searching && (text || failedMessage) && (
        <div className="mt-2 flex gap-1">
          {text && <CopyAnswer text={showRefusal ? REFUSAL_COPY : text} />}
          {developerMode && onInspect && (
            <Button type="button" variant="ghost" onClick={onInspect}>
              Inspect
            </Button>
          )}
          {onRegenerate && (
            <Button type="button" variant="ghost" size="icon" aria-label="Regenerate answer" onClick={onRegenerate}>
              <RefreshCw aria-hidden />
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

function CopyAnswer({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  return (
    <Button type="button" variant="ghost" size="icon" aria-label="Copy answer" onClick={() => void copy()}>
      {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
    </Button>
  );
}

