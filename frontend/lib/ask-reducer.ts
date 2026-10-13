import type { AskStreamEvent, Citation, RetrievedSource } from "./api";

/** The assistant turn fields an SSE event can change. */
export type AssistantTurn = {
  content: string;
  citations: Citation[];
  closest: RetrievedSource[];
  searching: boolean;
  failedMessage: string | null;
  refused: boolean;
};

export function reduceAskEvent(turn: AssistantTurn, event: AskStreamEvent): AssistantTurn {
  switch (event.event) {
    case "retrieval":
      return { ...turn, closest: event.data.chunks, searching: true };
    case "token":
      return { ...turn, content: turn.content + event.data.text, searching: false };
    case "retract":
      return {
        ...turn,
        content: event.data.text,
        searching: false,
        refused: event.data.refusal_reason != null,
        citations: event.data.refusal_reason != null ? [] : turn.citations,
      };
    case "citations":
      return { ...turn, citations: event.data.citations };
    case "error":
      return { ...turn, searching: false, failedMessage: event.data.message };
    case "done":
      if (event.data.status !== "refused" || turn.refused) return turn;
      return { ...turn, refused: true, searching: false };
  }
}
