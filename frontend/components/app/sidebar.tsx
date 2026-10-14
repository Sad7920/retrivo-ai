"use client";

import { UserButton } from "@clerk/nextjs";
import { cva } from "class-variance-authority";
import { cn } from "cn";
import { Menu, Plus, Settings, SquarePen, Trash2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { DeveloperSettings } from "@/components/app/developer-settings";
import { NewWorkspaceDialog } from "@/components/app/new-workspace-dialog";
import { useWorkspace } from "@/components/app/workspace-context";
import { Wordmark } from "@/components/retrivo/wordmark";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { errorMessage, type Workspace } from "@/lib/api";
import { ConfirmDelete } from "@/components/workspace/confirm-delete";

const sidebarLink = cva("focus-ring block truncate rounded-row px-2 py-1.5 text-sm", {
  variants: {
    active: {
      true: "bg-primary-tint font-medium text-link",
      false: "text-muted-foreground hover:bg-veil hover:text-foreground",
    },
  },
});

function SidebarBody({
  workspaces,
  onNavigate,
}: {
  workspaces: Workspace[];
  onNavigate: () => void;
}) {
  const pathname = usePathname();
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-3">
      <Wordmark href="/app" onClick={onNavigate} className="px-2 py-1" />

      <NewWorkspaceDialog
        trigger={
          <Button variant="secondary" size="sm" className="w-full justify-start">
            <Plus aria-hidden />
            New workspace
          </Button>
        }
      />

      <nav className="flex min-h-0 flex-1 flex-col overflow-y-auto" aria-label="Workspaces">
        <p className="text-label px-2 pb-2 text-subtle-foreground">Workspaces</p>

        {workspaces.length === 0 ? (
          <p className="px-2 text-xs text-subtle-foreground">No workspaces yet.</p>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {workspaces.map((workspace) => {
              const href = `/app/w/${workspace.id}`;
              const isActive = pathname === href;

              return (
                <li key={workspace.id}>
                  <Link
                    href={href}
                    onClick={onNavigate}
                    aria-current={isActive ? "page" : undefined}
                    className={cn(sidebarLink({ active: isActive }), "transition-colors")}
                  >
                    {workspace.name}
                  </Link>
                  {isActive && (
                    <Suspense fallback={<ConversationSkeleton />}>
                      <ConversationList workspaceId={workspace.id} onNavigate={onNavigate} />
                    </Suspense>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </nav>

      <div className="flex items-center justify-between border-t border-border pt-3">
        <UserButton />
        <div className="flex items-center gap-1">
          <Button type="button" variant="ghost" size="icon" aria-label="Settings" onClick={() => setSettingsOpen(true)}>
            <Settings aria-hidden />
          </Button>
          <ThemeToggle />
        </div>
      </div>
      <DeveloperSettings open={settingsOpen} onOpenChange={setSettingsOpen} />
    </div>
  );
}

function ConversationList({
  workspaceId,
  onNavigate,
}: {
  workspaceId: string;
  onNavigate: () => void;
}) {
  const searchParams = useSearchParams();
  const activeId = searchParams.get("c");
  const {
    conversations,
    conversationsLoading,
    conversationsError,
    deleteConversation,
    requestNewChat,
    notify,
  } = useWorkspace();
  const [pendingDelete, setPendingDelete] = useState<{ id: string; title: string } | null>(null);
  const [deleting, setDeleting] = useState(false);

  async function confirmDelete() {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      const id = pendingDelete.id;
      await deleteConversation(id);
      setPendingDelete(null);
      if (id === activeId) requestNewChat();
    } catch (error) {
      notify(errorMessage(error, "Could not delete that chat."));
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="mt-1 mb-2 ml-2 flex flex-col gap-0.5 border-l border-border pl-2">
      <button
        type="button"
        onClick={() => {
          requestNewChat();
          onNavigate();
        }}
        className="focus-ring flex items-center gap-2 rounded-row px-2 py-1.5 text-left text-sm text-muted-foreground hover:bg-veil hover:text-foreground"
      >
        <SquarePen className="size-4" aria-hidden />
        New chat
      </button>

      {conversationsLoading && conversations.length === 0 ? (
        <ConversationSkeleton />
      ) : conversationsError && conversations.length === 0 ? (
        <p className="px-2 py-1 text-xs text-error">{conversationsError}</p>
      ) : (
        <ul className="flex flex-col gap-0.5">
          {conversations.map((conversation) => {
            const active = conversation.id === activeId;
            return (
              <li key={conversation.id} className="flex items-center gap-0.5">
                <Link
                  href={`/app/w/${workspaceId}?c=${conversation.id}`}
                  onClick={onNavigate}
                  title={conversation.title}
                  aria-current={active ? "page" : undefined}
                  className={cn(sidebarLink({ active }), "min-w-0 flex-1")}
                >
                  {conversation.title}
                </Link>
                <button
                  type="button"
                  aria-label={`Delete ${conversation.title}`}
                  onClick={() => setPendingDelete({ id: conversation.id, title: conversation.title })}
                  className="focus-ring shrink-0 rounded-row p-1.5 text-subtle-foreground hover:bg-veil hover:text-foreground"
                >
                  <Trash2 className="size-3.5" aria-hidden />
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <ConfirmDelete
        open={pendingDelete !== null}
        onOpenChange={(open) => {
          if (!open) setPendingDelete(null);
        }}
        title="Delete this chat?"
        description={
          pendingDelete
            ? `“${pendingDelete.title}” will be removed from this workspace.`
            : "This chat will be removed from this workspace."
        }
        confirmLabel="Delete chat"
        pending={deleting}
        onConfirm={() => void confirmDelete()}
      />
    </div>
  );
}

function ConversationSkeleton() {
  return (
    <div className="flex flex-col gap-1 px-2 py-1" aria-hidden>
      <div className="h-7 animate-pulse rounded-row bg-veil" />
      <div className="h-7 animate-pulse rounded-row bg-veil" />
    </div>
  );
}

export function Sidebar({ workspaces }: { workspaces: Workspace[] }) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);

  return (
    <>
      <aside className="hidden h-full w-[260px] shrink-0 border-r border-border bg-sidebar md:block">
        <SidebarBody workspaces={workspaces} onNavigate={close} />
      </aside>

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Open navigation"
            className="fixed top-3 left-3 z-40 bg-surface md:hidden"
          >
            <Menu aria-hidden />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="w-[260px] bg-sidebar p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarBody workspaces={workspaces} onNavigate={close} />
        </SheetContent>
      </Sheet>
    </>
  );
}
