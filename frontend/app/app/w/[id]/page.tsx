import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ApiProblem } from "@/components/app/api-problem";
import { WorkspaceView } from "@/components/workspace/workspace-view";
import { getWorkspaces } from "@/lib/api-server";

type Params = PageProps<"/app/w/[id]">["params"];

export default function WorkspacePage({ params }: PageProps<"/app/w/[id]">) {
  return (
    <Suspense fallback={<WorkspaceSkeleton />}>
      <WorkspaceDetail params={params} />
    </Suspense>
  );
}

async function WorkspaceDetail({ params }: { params: Params }) {
  const { id } = await params;
  const result = await getWorkspaces();

  if (!result.ok) {
    return (
      <div className="px-6 py-8 pt-16 md:pt-8">
        <ApiProblem result={result} />
      </div>
    );
  }

  const workspace = result.workspaces.find((candidate) => candidate.id === id);
  if (!workspace) notFound();

  return (
    <Suspense fallback={<WorkspaceSkeleton />}>
      <WorkspaceView workspaceId={workspace.id} workspaceName={workspace.name} />
    </Suspense>
  );
}

function WorkspaceSkeleton() {
  return (
    <div className="flex h-full min-h-0" aria-hidden>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="h-14 border-b border-border" />
        <div className="mx-auto flex w-full max-w-[760px] flex-1 flex-col gap-4 px-4 py-8">
          <div className="h-8 w-48 animate-pulse rounded-row bg-veil" />
          <div className="h-24 animate-pulse rounded-row bg-veil" />
        </div>
      </div>
      <div className="hidden w-[380px] border-l border-border lg:block" />
    </div>
  );
}
