"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useWorkspace } from "@/components/app/workspace-context";
import { UserMessage } from "@/components/retrivo/message";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { CitedAnswer } from "@/components/workspace/cited-answer";
import { Composer } from "@/components/workspace/composer";
import { ConfirmDelete } from "@/components/workspace/confirm-delete";
import { UploadDialog } from "@/components/workspace/upload-dialog";
import { WorkspacePanel, type PanelTab } from "@/components/workspace/workspace-panel";
import {
  errorMessage,
  isAbortError,
  type ChatMessage,
  type Citation,
  type RetrievedSource,
  type WorkspaceDocument,
} from "@/lib/api";
import { useApi } from "@/lib/use-api";

type UiMessage = {
  key: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  closest: RetrievedSource[];
  searching: boolean;
  failedMessage: string | null;
};

export function WorkspaceView({
  workspaceId,
  workspaceName,
}: {
  workspaceId: string;
  workspaceName: string;
}) {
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
  const [tab, setTab] = useState<PanelTab>("documents");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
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

  const hasReady = documents.some((document) => document.status === "ready");
  const hasInflight = documents.some(
    (document) => document.status === "pending" || document.status === "parsed"
  );
  const title = conversations.find((conversation) => conversation.id === conversationId)?.title ?? workspaceName;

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
  }, [conversationId, notify]);

  useEffect(() => {
    const scroller = scrollerRef.current;
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }, [messages]);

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
            patch(assistantKey, { closest: event.data.chunks, searching: true });
            return;
          }
          if (event.event === "token") {
            setMessages((current) =>
              current.map((message) =>
                message.key === assistantKey
                  ? { ...message, content: message.content + event.data.text, searching: false }
                  : message
              )
            );
            return;
          }
          if (event.event === "citations") {
            patch(assistantKey, { citations: event.data.citations });
            return;
          }
          if (event.event === "error") {
            patch(assistantKey, { searching: false, failedMessage: event.data.message });
            notify(event.data.message);
            return;
          }
          if (event.event === "done") {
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
        patch(assistantKey, { searching: false, failedMessage: message });
        notify(message);
      }
    } finally {
      if (abortRef.current === controller) abortRef.current = null;
      if (generation === epoch.current) setStreaming(false);
    }
  }

  function patch(key: string, partial: Partial<UiMessage>) {
    setMessages((current) =>
      current.map((message) => (message.key === key ? { ...message, ...partial } : message))
    );
  }

  function selectCitation(messageKey: string, index: number) {
    setActiveCitation({ messageKey, index });
    setTab("sources");
    if (!window.matchMedia("(min-width: 1024px)").matches) setSheetOpen(true);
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
  const showUploadEmpty =
    !documentsLoading && !messagesLoading && messages.length === 0 && !hasReady && !hasInflight;
  const showProcessingEmpty =
    !documentsLoading && !messagesLoading && messages.length === 0 && !hasReady && hasInflight;
  const showComposer = !showUploadEmpty && !(documentsLoading && messages.length === 0);

  const panelProps = {
    tab,
    onTabChange: setTab,
    citations: selected?.citations ?? [],
    activeIndex: activeCitation?.index ?? null,
    onSelect: (index: number) => {
      if (selected) selectCitation(selected.key, index);
    },
    documents,
    documentsLoading,
    documentsError,
    onUpload: () => setUploadOpen(true),
    onDelete: setPendingDelete,
    onRetry: () => void refreshDocuments(),
  };

  return (
    <div className="flex h-full min-h-0">
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-border pr-4 pl-14 md:pl-4">
          <p className="truncate text-sm font-medium text-foreground">{title}</p>
          <Button type="button" variant="ghost" size="sm" className="lg:hidden" onClick={() => setSheetOpen(true)}>
            Sources
          </Button>
        </header>

        <div className="mx-auto flex min-h-0 w-full max-w-[760px] flex-1 flex-col px-4">
          <div ref={scrollerRef} className="flex min-h-0 flex-1 flex-col overflow-y-auto py-6">
            {documentsLoading && messages.length === 0 ? (
              <ThreadSkeleton />
            ) : messagesLoading && messages.length === 0 ? (
              <ThreadSkeleton />
            ) : showUploadEmpty ? (
              <EmptyState
                heading="Add a document"
                body="Upload a PDF or Markdown file, or add a public page."
                action="Upload a document"
                onAction={() => setUploadOpen(true)}
              />
            ) : showProcessingEmpty ? (
              <EmptyState
                heading="Documents are processing"
                body="You can ask a question once a document is ready."
              />
            ) : (
              <div className="flex flex-col gap-6">
                {messages.length === 0 && (
                  <EmptyState
                    heading="Ask this workspace"
                    body="Answers cite the paragraph they came from."
                  />
                )}
                {messages.map((message) =>
                  message.role === "user" ? (
                    <UserMessage key={message.key}>{message.content}</UserMessage>
                  ) : (
                    <CitedAnswer
                      key={message.key}
                      text={message.content}
                      citations={message.citations}
                      closest={message.closest}
                      activeIndex={
                        activeCitation?.messageKey === message.key ? activeCitation.index : null
                      }
                      searching={message.searching}
                      failedMessage={message.failedMessage}
                      onSelect={(index) => selectCitation(message.key, index)}
                      onRegenerate={
                        message.key === lastAssistantKey && !streaming
                          ? () => {
                              const prior = [...messages]
                                .reverse()
                                .find((candidate) => candidate.role === "user");
                              if (prior) void send(prior.content);
                            }
                          : undefined
                      }
                    />
                  )
                )}
              </div>
            )}
          </div>

          {showComposer && (
            <Composer
              disabled={!hasReady}
              disabledHint={
                hasInflight
                  ? "Waiting for a document to finish processing."
                  : "Upload a document to ask a question."
              }
              pending={streaming}
              onSend={(question) => void send(question)}
            />
          )}
        </div>
      </div>

      <aside className="hidden h-full w-[380px] shrink-0 border-l border-border lg:block">
        <WorkspacePanel {...panelProps} />
      </aside>

      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="right" className="w-[min(100%,380px)] bg-surface p-0 sm:max-w-[380px]">
          <SheetTitle className="sr-only">Sources and documents</SheetTitle>
          <WorkspacePanel {...panelProps} />
        </SheetContent>
      </Sheet>

      <UploadDialog
        open={uploadOpen}
        onOpenChange={setUploadOpen}
        workspaceId={workspaceId}
        onUploaded={() => {
          setTab("documents");
          void refreshDocuments();
          if (!window.matchMedia("(min-width: 1024px)").matches) setSheetOpen(true);
        }}
      />

      <ConfirmDelete
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null);
        }}
        title="Delete this document?"
        description={
          pendingDelete
            ? `“${pendingDelete.name}” and its indexed passages will be removed.`
            : "This document and its indexed passages will be removed."
        }
        confirmLabel="Delete document"
        pending={deleting}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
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
  };
}

function EmptyState({
  heading,
  body,
  action,
  onAction,
}: {
  heading: string;
  body: string;
  action?: string;
  onAction?: () => void;
}) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
      <h2 className="font-display text-[28px] text-balance text-foreground">{heading}</h2>
      <p className="mt-3 max-w-sm text-muted-foreground">{body}</p>
      {action && onAction && (
        <Button type="button" className="mt-6" onClick={onAction}>
          {action}
        </Button>
      )}
    </div>
  );
}

function ThreadSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-hidden>
      <div className="ml-auto h-10 w-2/5 animate-pulse rounded-[20px] bg-veil" />
      <div className="h-24 animate-pulse rounded-row bg-veil" />
    </div>
  );
}
