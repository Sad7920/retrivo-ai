"use client";

import { UserButton } from "@clerk/nextjs";
import { cn } from "cn";
import { Menu, Plus } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { NewWorkspaceDialog } from "@/components/app/new-workspace-dialog";
import { Wordmark } from "@/components/retrivo/wordmark";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import type { Workspace } from "@/lib/api";

function SidebarBody({ workspaces }: { workspaces: Workspace[] }) {
  const pathname = usePathname();

  return (
    <div className="flex h-full flex-col gap-4 p-3">
      <Wordmark href="/app" className="px-2 py-1" />

      <NewWorkspaceDialog
        trigger={
          <Button variant="secondary" size="sm" className="w-full justify-start">
            <Plus aria-hidden />
            New workspace
          </Button>
        }
      />

      <nav className="min-h-0 flex-1 overflow-y-auto" aria-label="Workspaces">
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
                    aria-current={isActive ? "page" : undefined}
                    className={cn(
                      "block truncate rounded-row px-2 py-1.5 text-sm transition-colors",
                      "focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary",
                      isActive
                        ? "bg-primary-tint font-medium text-link"
                        : "text-muted-foreground hover:bg-veil hover:text-foreground"
                    )}
                  >
                    {workspace.name}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </nav>

      <div className="flex items-center justify-between border-t border-border pt-3">
        <UserButton />
        <ThemeToggle />
      </div>
    </div>
  );
}

export function Sidebar({ workspaces }: { workspaces: Workspace[] }) {
  const [open, setOpen] = useState(false);

  return (
    <>
      <aside className="hidden w-[260px] shrink-0 border-r border-border bg-sidebar md:block">
        <SidebarBody workspaces={workspaces} />
      </aside>

      {/* On mobile the sidebar becomes a sheet. */}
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
          <SidebarBody workspaces={workspaces} />
        </SheetContent>
      </Sheet>
    </>
  );
}
