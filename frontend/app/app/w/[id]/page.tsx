import { cn } from "cn";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { ApiProblem } from "@/components/app/api-problem";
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

  // The sidebar already loaded this list, and `getWorkspaces` is cached per
  // request, so resolving the name here costs no extra call.
  const result = await getWorkspaces();

  if (!result.ok) {
    return (
      <Shell title="Workspace">
        <div className="col-span-full px-6 py-8">
          <ApiProblem result={result} />
        </div>
      </Shell>
    );
  }

  const workspace = result.workspaces.find((candidate) => candidate.id === id);
  if (!workspace) notFound();

  return (
    <Shell title={workspace.name}>
      <Placeholder heading="Documents" className="border-b lg:border-r lg:border-b-0">
        Uploading and ingestion arrive in the next milestone.
      </Placeholder>
      <Placeholder heading="Chat">Asking questions arrives once retrieval is in place.</Placeholder>
    </Shell>
  );
}

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-border px-6 py-4 pt-16 md:pt-4">
        <h1 className="font-display text-[22px] text-foreground">{title}</h1>
      </header>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">{children}</div>
    </div>
  );
}

function Placeholder({
  heading,
  className,
  children,
}: {
  heading: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={cn("flex-1 border-border px-6 py-8", className)}>
      <h2 className="text-label text-subtle-foreground">{heading}</h2>
      <p className="mt-3 text-sm text-muted-foreground">{children}</p>
    </section>
  );
}

function WorkspaceSkeleton() {
  return (
    <div className="flex min-h-dvh flex-col" aria-hidden>
      <header className="border-b border-border px-6 py-4 pt-16 md:pt-4">
        <div className="h-6.5 w-48 animate-pulse rounded-row bg-veil" />
      </header>
    </div>
  );
}
