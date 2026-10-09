"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  errorMessage,
  type Conversation,
  type WorkspaceDocument,
} from "@/lib/api";
import { useApi } from "@/lib/use-api";

type WorkspaceContextValue = {
  workspaceId: string | null;
  documents: WorkspaceDocument[];
  documentsLoading: boolean;
  documentsError: string | null;
  refreshDocuments: () => Promise<void>;
  conversations: Conversation[];
  conversationsLoading: boolean;
  conversationsError: string | null;
  refreshConversations: () => Promise<void>;
  deleteConversation: (id: string) => Promise<void>;
  notify: (message: string) => void;
  registerNewChat: (handler: () => void) => () => void;
  requestNewChat: () => void;
};

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const getApi = useApi();
  const workspaceId = workspaceIdFromPath(pathname);

  const [documents, setDocuments] = useState<WorkspaceDocument[]>([]);
  const [documentsError, setDocumentsError] = useState<string | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationsError, setConversationsError] = useState<string | null>(null);
  const [fetchedFor, setFetchedFor] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const newChatRef = useRef<(() => void) | null>(null);

  const notify = useCallback((message: string) => setToast(message), []);
  const dismissToast = useCallback(() => setToast(null), []);

  const refreshDocuments = useCallback(async () => {
    if (!workspaceId) return;
    try {
      const api = await getApi();
      setDocuments(await api.listDocuments(workspaceId));
      setDocumentsError(null);
    } catch (error) {
      setDocumentsError(errorMessage(error, "Could not refresh documents."));
    }
  }, [getApi, workspaceId]);

  const refreshConversations = useCallback(async () => {
    if (!workspaceId) return;
    try {
      const api = await getApi();
      setConversations(await api.listConversations(workspaceId));
      setConversationsError(null);
    } catch (error) {
      setConversationsError(errorMessage(error, "Could not refresh chats."));
    }
  }, [getApi, workspaceId]);

  const deleteConversation = useCallback(
    async (id: string) => {
      const api = await getApi();
      await api.deleteConversation(id);
      setConversations((current) => current.filter((conversation) => conversation.id !== id));
    },
    [getApi]
  );

  const registerNewChat = useCallback((handler: () => void) => {
    newChatRef.current = handler;
    return () => {
      if (newChatRef.current === handler) newChatRef.current = null;
    };
  }, []);

  const requestNewChat = useCallback(() => {
    if (newChatRef.current) {
      newChatRef.current();
      return;
    }
    if (workspaceId) router.push(`/app/w/${workspaceId}`);
  }, [router, workspaceId]);

  useEffect(() => {
    if (!workspaceId) return;

    let cancelled = false;
    void (async () => {
      try {
        const api = await getApi();
        const [docs, chats] = await Promise.all([
          api.listDocuments(workspaceId),
          api.listConversations(workspaceId),
        ]);
        if (cancelled) return;
        setDocuments(docs);
        setConversations(chats);
        setDocumentsError(null);
        setConversationsError(null);
        setFetchedFor(workspaceId);
      } catch (error) {
        if (cancelled) return;
        const message = errorMessage(error, "Could not load this workspace.");
        setDocuments([]);
        setConversations([]);
        setDocumentsError(message);
        setConversationsError(message);
        setFetchedFor(workspaceId);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [getApi, workspaceId]);

  const fetched = workspaceId !== null && fetchedFor === workspaceId;
  const needsPoll =
    fetched && documents.some((document) => document.status === "pending" || document.status === "parsed");

  useEffect(() => {
    if (!workspaceId || !needsPoll) return;
    const timer = window.setInterval(() => {
      void refreshDocuments();
    }, 2000);
    return () => window.clearInterval(timer);
  }, [needsPoll, refreshDocuments, workspaceId]);

  const value = useMemo(() => {
    const documentsLoading = workspaceId !== null && !fetched;
    return {
      workspaceId,
      documents: fetched ? documents : [],
      documentsLoading,
      documentsError: fetched ? documentsError : null,
      refreshDocuments,
      conversations: fetched ? conversations : [],
      conversationsLoading: documentsLoading,
      conversationsError: fetched ? conversationsError : null,
      refreshConversations,
      deleteConversation,
      notify,
      registerNewChat,
      requestNewChat,
    };
  }, [
    conversations,
    conversationsError,
    deleteConversation,
    documents,
    documentsError,
    fetched,
    notify,
    refreshConversations,
    refreshDocuments,
    registerNewChat,
    requestNewChat,
    workspaceId,
  ]);

  return (
    <WorkspaceContext.Provider value={value}>
      {children}
      <Toast message={toast} onDismiss={dismissToast} />
    </WorkspaceContext.Provider>
  );
}

export function useWorkspace(): WorkspaceContextValue {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error("useWorkspace must be used inside WorkspaceProvider");
  return value;
}

function workspaceIdFromPath(pathname: string): string | null {
  const match = pathname.match(/^\/app\/w\/([^/]+)/);
  return match?.[1] ?? null;
}

function Toast({ message, onDismiss }: { message: string | null; onDismiss: () => void }) {
  useEffect(() => {
    if (!message) return;
    const timer = window.setTimeout(onDismiss, 5000);
    return () => window.clearTimeout(timer);
  }, [message, onDismiss]);

  if (!message) return null;

  return (
    <div className="fixed bottom-4 left-1/2 z-50 flex w-[min(100%-2rem,24rem)] -translate-x-1/2 items-start gap-3 rounded-row border border-border bg-surface-raised px-4 py-3 shadow-popover dark:border-border-strong">
      <p role="alert" className="min-w-0 flex-1 text-sm text-error">
        {message}
      </p>
      <Button type="button" variant="ghost" size="sm" onClick={onDismiss}>
        Dismiss
      </Button>
    </div>
  );
}
