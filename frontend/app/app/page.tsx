import { Plus } from "lucide-react";
import { Suspense } from "react";

import { ApiProblem } from "@/components/app/api-problem";
import { NewWorkspaceDialog } from "@/components/app/new-workspace-dialog";
import { WorkspaceCard } from "@/components/app/workspace-card";
import { Button } from "@/components/ui/button";
import { getWorkspaces } from "@/lib/api-server";

export const metadata = { title: "Workspaces — Retrivo AI" };

export default function WorkspacesPage() {
  return (
    <main className="mx-auto h-full w-full max-w-5xl overflow-y-auto px-6 py-10 pt-16 md:pt-10">
      <Suspense fallback={<WorkspaceGridSkeleton />}>
        <Workspaces />
      </Suspense>
    </main>
  );
}

async function Workspaces() {
  const result = await getWorkspaces();
  const workspaces = result.ok ? result.workspaces : [];

  return (
    <>
      <PageHeader showNewButton={workspaces.length > 0} />

      {!result.ok ? (
        <div className="mt-8">
          <ApiProblem result={result} />
        </div>
      ) : workspaces.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {workspaces.map((workspace) => (
            <WorkspaceCard key={workspace.id} workspace={workspace} />
          ))}
        </div>
      )}
    </>
  );
}

function PageHeader({ showNewButton }: { showNewButton: boolean }) {
  return (
    <header className="flex min-h-9 flex-wrap items-center justify-between gap-4">
      <h1 className="font-display text-[32px] text-foreground">Workspaces</h1>
      {showNewButton && (
        <NewWorkspaceDialog
          trigger={
            <Button>
              <Plus aria-hidden />
              New workspace
            </Button>
          }
        />
      )}
    </header>
  );
}

function EmptyState() {
  return (
    <div className="mt-20 flex flex-col items-center text-center">
      <h2 className="font-display text-[32px] text-foreground">No workspaces yet</h2>
      <p className="mt-3 max-w-sm text-muted-foreground">
        A workspace holds a set of documents and the conversations about them.
      </p>
      <div className="mt-6">
        <NewWorkspaceDialog
          trigger={
            <Button size="lg">
              <Plus aria-hidden />
              Create your first workspace
            </Button>
          }
        />
      </div>
    </div>
  );
}

function WorkspaceGridSkeleton() {
  return (
    <>
      <PageHeader showNewButton={false} />
      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-hidden>
        {[0, 1, 2].map((index) => (
          <div
            key={index}
            className="h-26 animate-pulse rounded-card border border-border bg-veil"
          />
        ))}
      </div>
    </>
  );
}
