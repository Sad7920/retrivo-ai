import type { AskDebug, AskStreamEvent, Citation, RefusalReason, RetrievedSource } from "./api";

/** The assistant turn fields an SSE event can change. */
export type AssistantTurn = {
  content: string;
  citations: Citation[];
  closest: RetrievedSource[];
  searching: boolean;
  failedMessage: string | null;
  refused: boolean;
  refusalReason: RefusalReason | null;
  debug: AskDebug | null;
  retracted: boolean;
  messageId: string | null;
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
        refusalReason: event.data.refusal_reason,
        retracted: event.data.refusal_reason != null,
        citations: event.data.refusal_reason != null ? [] : turn.citations,
      };
    case "citations":
      return { ...turn, citations: event.data.citations };
    case "error":
      return { ...turn, searching: false, failedMessage: event.data.message };
    case "done": {
      const refused = event.data.status === "refused" || turn.refused;
      const debug = event.data.debug ?? turn.debug;
      const refusalReason = event.data.refusal_reason ?? turn.refusalReason;
      const messageId = event.data.message_id;
      if (
        refused === turn.refused &&
        debug === turn.debug &&
        refusalReason === turn.refusalReason &&
        messageId === turn.messageId &&
        !turn.searching
      ) {
        return turn;
      }
      return { ...turn, refused, searching: false, debug, refusalReason, messageId };
    }
  }
}
