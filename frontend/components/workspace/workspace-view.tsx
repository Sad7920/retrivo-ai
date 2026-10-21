"use client";

import { XIcon } from "lucide-react";
import { useState } from "react";

import { useDeveloperMode } from "@/components/app/developer-mode";
import { UserMessage } from "@/components/retrivo/message";
import { Button } from "@/components/ui/button";
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { CitedAnswer } from "@/components/workspace/cited-answer";
import { Composer } from "@/components/workspace/composer";
import { ConfirmDelete } from "@/components/workspace/confirm-delete";
import { DebugPanel } from "@/components/workspace/debug-panel";
import { ThreadEmpty, ThreadSkeleton } from "@/components/workspace/thread-states";
import { UploadDialog } from "@/components/workspace/upload-dialog";
import { useWorkspaceThread, type UiMessage } from "@/components/workspace/use-workspace-thread";
import { WorkspacePanel, type PanelTab } from "@/components/workspace/workspace-panel";
import type { Citation, DebugCandidate } from "@/lib/api";
import { candidatePassage, candidateToCitation, closestCandidates, sourcePassage } from "@/lib/debug-candidate";
import type { ClosestPassage } from "@/components/retrivo/refusal-card";

export function WorkspaceView({
  workspaceId,
  workspaceName,
}: {
  workspaceId: string;
  workspaceName: string;
}) {
  const {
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
    selectCitation: markCitation,
    selectChunk,
    ensureDebug,
  } = useWorkspaceThread(workspaceId, workspaceName);
  const { enabled: developerMode } = useDeveloperMode();
  const [tab, setTab] = useState<PanelTab>("documents");
  const [sheetOpen, setSheetOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [inspectKey, setInspectKey] = useState<string | null>(null);
  const [heldInspect, setHeldInspect] = useState<UiMessage | null>(null);

  const showUploadEmpty =
    !documentsLoading && !messagesLoading && messages.length === 0 && !hasReady && !hasInflight;
  const showProcessingEmpty =
    !documentsLoading && !messagesLoading && messages.length === 0 && !hasReady && hasInflight;
  const showComposer = !showUploadEmpty && !(documentsLoading && messages.length === 0);

  function selectCitation(messageKey: string, index: number) {
    const openSheet = markCitation(messageKey, index);
    setTab("sources");
    if (openSheet) setSheetOpen(true);
  }

  function showChunk(messageKey: string, citation: Citation) {
    const openSheet = selectChunk(messageKey, citation);
    setTab("sources");
    if (openSheet) {
      setInspectKey(null);
      setSheetOpen(true);
    }
  }

  function openCandidate(message: UiMessage, candidate: DebugCandidate) {
    const existing = message.citations.find((item) => item.chunk_id === candidate.chunk_id);
    showChunk(message.key, existing ?? candidateToCitation(candidate));
  }

  function openPassage(message: UiMessage, chunkId: string) {
    const candidate = message.debug?.candidates.find((item) => item.chunk_id === chunkId);
    if (candidate) {
      openCandidate(message, candidate);
      return;
    }
    const source = message.closest.find((item) => item.chunk_id === chunkId);
    if (source) showChunk(message.key, source);
  }

  const inspected = messages.find((message) => message.key === inspectKey) ?? null;
  if (inspected && inspected !== heldInspect) setHeldInspect(inspected);
  const panelMessage = inspected ?? heldInspect;
  const baseCitations = selected?.citations ?? [];
  const preview =
    activeCitation && activeCitation.messageKey === selected?.key ? activeCitation.citation : null;
  const panelCitations =
    preview && !baseCitations.some((item) => item.chunk_id === preview.chunk_id)
      ? [preview, ...baseCitations]
      : baseCitations;

  const panelProps = {
    tab,
    onTabChange: setTab,
    citations: panelCitations,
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
              <ThreadEmpty
                heading="Add a document"
                body="Upload a PDF or Markdown file, or add a public page."
                action="Upload a document"
                onAction={() => setUploadOpen(true)}
              />
            ) : showProcessingEmpty ? (
              <ThreadEmpty
                heading="Documents are processing"
                body="You can ask a question once a document is ready."
              />
            ) : (
              <ThreadMessages
                messages={messages}
                activeCitation={activeCitation}
                streaming={streaming}
                developerMode={developerMode}
                lastAssistantKey={lastAssistantKey}
                onSelect={selectCitation}
                onRegenerate={(question) => void send(question)}
                onInspect={(key) => {
                  void ensureDebug(key).then(() => setInspectKey(key));
                }}
                onOpenPassage={openPassage}
              />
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

      <Drawer
        swipeDirection="left"
        open={inspectKey !== null}
        onOpenChange={(open) => {
          if (!open) setInspectKey(null);
        }}
        // direction="right"
        autoFocus
      >
        <DrawerContent className="h-full bg-surface p-0 data-[vaul-drawer-direction=right]:w-inspect! data-[vaul-drawer-direction=right]:max-w-none! data-[vaul-drawer-direction=right]:sm:max-w-none! data-[vaul-drawer-direction=right]:lg:w-inspect-beside! data-[vaul-drawer-direction=right]:lg:right-sources!">
          <DrawerHeader className="border-b border-border pr-12">
            <DrawerTitle>Retrieval</DrawerTitle>
            <DrawerDescription>How this answer was retrieved.</DrawerDescription>
          </DrawerHeader>
          <DrawerClose asChild>
            <Button variant="ghost" className="absolute top-3 right-3" size="icon-sm" aria-label="Close">
              <XIcon />
            </Button>
          </DrawerClose>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">
            <DebugPanel
              debug={panelMessage?.debug ?? null}
              onOpenCandidate={(candidate) => {
                if (panelMessage) openCandidate(panelMessage, candidate);
              }}
            />
          </div>
        </DrawerContent>
      </Drawer>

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

function ThreadMessages({
  messages,
  activeCitation,
  streaming,
  developerMode,
  lastAssistantKey,
  onSelect,
  onRegenerate,
  onInspect,
  onOpenPassage,
}: {
  messages: UiMessage[];
  activeCitation: { messageKey: string; index: number } | null;
  streaming: boolean;
  developerMode: boolean;
  lastAssistantKey: string | undefined;
  onSelect: (messageKey: string, index: number) => void;
  onRegenerate: (question: string) => void;
  onInspect: (messageKey: string) => void;
  onOpenPassage: (message: UiMessage, chunkId: string) => void;
}) {
  return (
    <div className="flex flex-col gap-6">
      {messages.length === 0 && (
        <ThreadEmpty heading="Ask this workspace" body="Answers cite the paragraph they came from." />
      )}
      {messages.map((message) =>
        message.role === "user" ? (
          <UserMessage key={message.key}>{message.content}</UserMessage>
        ) : (
          <CitedAnswer
            key={message.key}
            text={message.content}
            citations={message.citations}
            passages={passagesFor(message)}
            activeIndex={activeCitation?.messageKey === message.key ? activeCitation.index : null}
            searching={message.searching}
            failedMessage={message.failedMessage}
            refused={message.refused}
            refusalReason={message.refusalReason}
            retracted={message.retracted}
            developerMode={developerMode}
            onInspect={() => onInspect(message.key)}
            onOpenPassage={(id) => onOpenPassage(message, id)}
            onSelect={(index) => onSelect(message.key, index)}
            onRegenerate={
              message.key === lastAssistantKey && !streaming
                ? () => {
                    const prior = [...messages].reverse().find((candidate) => candidate.role === "user");
                    if (prior) onRegenerate(prior.content);
                  }
                : undefined
            }
          />
        )
      )}
    </div>
  );
}

function passagesFor(message: UiMessage): ClosestPassage[] {
  if (message.debug && message.debug.candidates.length > 0) {
    return closestCandidates(message.debug).map(candidatePassage);
  }
  return message.closest.slice(0, 3).map(sourcePassage);
}
