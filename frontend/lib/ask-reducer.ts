import type { AskStreamEvent, Citation, RetrievedSource } from "./api";

/** The assistant turn fields an SSE event can change. `done` is a no-op so later events can be added as new arms. */
export type AssistantTurn = {
  content: string;
  citations: Citation[];
  closest: RetrievedSource[];
  searching: boolean;
  failedMessage: string | null;
};

export function reduceAskEvent(turn: AssistantTurn, event: AskStreamEvent): AssistantTurn {
  switch (event.event) {
    case "retrieval":
      return { ...turn, closest: event.data.chunks, searching: true };
    case "token":
      return { ...turn, content: turn.content + event.data.text, searching: false };
    case "citations":
      return { ...turn, citations: event.data.citations };
    case "error":
      return { ...turn, searching: false, failedMessage: event.data.message };
    case "done":
      return turn;
  }
}
