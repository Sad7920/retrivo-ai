import { DeveloperProvider } from "@/components/app/developer-mode";
import { Sidebar } from "@/components/app/sidebar";
import { WorkspaceProvider } from "@/components/app/workspace-context";
import type { Workspace } from "@/lib/api";

export function AppShell({
  workspaces,
  children,
}: {
  workspaces: Workspace[];
  children: React.ReactNode;
}) {
  return (
    <WorkspaceProvider>
      <DeveloperProvider>
        <div className="flex h-dvh overflow-hidden">
          <Sidebar workspaces={workspaces} />
          <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">{children}</div>
        </div>
      </DeveloperProvider>
    </WorkspaceProvider>
  );
}
