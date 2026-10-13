"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useWorkspace } from "@/components/app/workspace-context";
import {
  errorMessage,
  isAbortError,
  type AskStreamEvent,
  type ChatMessage,
  type Citation,
  type RetrievedSource,
  type WorkspaceDocument,
} from "@/lib/api";
import { reduceAskEvent } from "@/lib/ask-reducer";
import { isRefusal } from "@/lib/source-format";
import { useApi } from "@/lib/use-api";

export type UiMessage = {
  key: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  closest: RetrievedSource[];
  searching: boolean;
  failedMessage: string | null;
  refused: boolean;
};

export function useWorkspaceThread(workspaceId: string, workspaceName: string) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const getApi = useApi();
  const {
    documents,
    documentsLoading,
    documentsError,
    refreshDocuments,
    refreshConversations,
    conversations,
    notify,
    registerNewChat,
  } = useWorkspace();

  const conversationId = searchParams.get("c");
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<WorkspaceDocument | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [activeCitation, setActiveCitation] = useState<{ messageKey: string; index: number } | null>(
    null
  );

  const scrollerRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<AbortController | null>(null);
  const loadedFor = useRef<string | null>(null);
  const epoch = useRef(0);
  const getApiRef = useRef(getApi);

  useEffect(() => {
    getApiRef.current = getApi;
  }, [getApi]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const hasReady = documents.some((document) => document.status === "ready");
  const hasInflight = documents.some(
    (document) => document.status === "pending" || document.status === "parsed"
  );
  const title =
    conversations.find((conversation) => conversation.id === conversationId)?.title ?? workspaceName;

  useEffect(() => {
    return registerNewChat(() => {
      epoch.current += 1;
      abortRef.current?.abort();
      abortRef.current = null;
      loadedFor.current = null;
      setStreaming(false);
      setMessages([]);
      setActiveCitation(null);
      router.push(`/app/w/${workspaceId}`);
    });
  }, [registerNewChat, router, workspaceId]);

  useEffect(() => {
    if (conversationId && loadedFor.current === conversationId) return;

    const generation = ++epoch.current;
    abortRef.current?.abort();
    abortRef.current = null;

    let cancelled = false;
    void (async () => {
      await Promise.resolve();
      if (cancelled || generation !== epoch.current) return;
      setStreaming(false);
      setActiveCitation(null);

      if (!conversationId) {
        loadedFor.current = null;
        setMessages([]);
        setMessagesLoading(false);
        return;
      }

      setMessages([]);
      setMessagesLoading(true);
      try {
        const rows = await (await getApiRef.current()).listMessages(conversationId);
        if (cancelled || generation !== epoch.current) return;
        loadedFor.current = conversationId;
        setMessages(rows.map(toUi));
      } catch (error) {
        if (!cancelled && generation === epoch.current && !isAbortError(error)) {
          notify(errorMessage(error, "Could not load this conversation."));
        }
      } finally {
        if (!cancelled && generation === epoch.current) setMessagesLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [conversationId, workspaceId, notify]);

  useEffect(() => {
    const scroller = scrollerRef.current;
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }, [messages]);

  function apply(key: string, event: AskStreamEvent) {
    setMessages((current) => {
      let changed = false;
      const next = current.map((message) => {
        if (message.key !== key) return message;
        const reduced = reduceAskEvent(message, event);
        if (reduced === message) return message;
        changed = true;
        return { ...message, ...reduced };
      });
      return changed ? next : current;
    });
  }

  async function send(question: string) {
    if (!hasReady || streaming) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const generation = epoch.current;
    setStreaming(true);

    const userKey = crypto.randomUUID();
    const assistantKey = crypto.randomUUID();
    setMessages((current) => [
      ...current,
      emptyMessage(userKey, "user", question),
      { ...emptyMessage(assistantKey, "assistant", ""), searching: true },
    ]);

    const conversationForRequest = conversationId;

    try {
      const api = await getApi();
      await api.askStream(
        workspaceId,
        { question, conversation_id: conversationForRequest },
        (event) => {
          if (generation !== epoch.current) return;
          if (event.event === "retrieval") {
            loadedFor.current = event.data.conversation_id;
            apply(assistantKey, event);
            return;
          }
          if (event.event === "token" || event.event === "citations" || event.event === "retract") {
            apply(assistantKey, event);
            return;
          }
          if (event.event === "error") {
            apply(assistantKey, event);
            notify(event.data.message);
            return;
          }
          if (event.event === "done") {
            apply(assistantKey, event);
            const id = event.data.conversation_id;
            loadedFor.current = id;
            void refreshConversations();
            if (conversationForRequest !== id) {
              router.replace(`/app/w/${workspaceId}?c=${id}`);
            }
          }
        },
        controller.signal
      );
    } catch (error) {
      if (generation === epoch.current && !isAbortError(error)) {
        const message = errorMessage(error, "The question could not be sent.");
        apply(assistantKey, {
          event: "error",
          data: { message },
        });
        notify(message);
      }
    } finally {
      const stillCurrent = abortRef.current === controller;
      if (stillCurrent) abortRef.current = null;
      if (generation === epoch.current) {
        if (stillCurrent) {
          setMessages((current) =>
            current.map((message) =>
              message.key === assistantKey && message.searching ? { ...message, searching: false } : message
            )
          );
        }
        setStreaming(false);
      }
    }
  }

  function selectCitation(messageKey: string, index: number) {
    setActiveCitation({ messageKey, index });
    return !window.matchMedia("(min-width: 1024px)").matches;
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      const api = await getApi();
      await api.deleteDocument(pendingDelete.id);
      setPendingDelete(null);
      await refreshDocuments();
    } catch (error) {
      notify(errorMessage(error, "Could not delete that document."));
    } finally {
      setDeleting(false);
    }
  }

  const selected = messages.find((message) => message.key === activeCitation?.messageKey);
  const lastAssistantKey = [...messages].reverse().find((message) => message.role === "assistant")?.key;

  return {
    conversationId,
    documents,
    documentsLoading,
    documentsError,
    refreshDocuments,
    messages,
    messagesLoading,
    streaming,
    pendingDelete,
    setPendingDelete,
    deleting,
    confirmDelete,
    activeCitation,
    scrollerRef,
    hasReady,
    hasInflight,
    title,
    selected,
    lastAssistantKey,
    send,
    selectCitation,
  };
}

function emptyMessage(key: string, role: UiMessage["role"], content: string): UiMessage {
  return {
    key,
    role,
    content,
    citations: [],
    closest: [],
    searching: false,
    failedMessage: null,
    refused: false,
  };
}

function toUi(message: ChatMessage): UiMessage {
  return {
    key: message.id,
    role: message.role,
    content: message.content,
    citations: message.citations ?? [],
    closest: [],
    searching: false,
    failedMessage: null,
    refused: message.status === "refused" || isRefusal(message.content),
  };
}
