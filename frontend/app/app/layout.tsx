import { auth } from "@clerk/nextjs/server";

import { Sidebar } from "@/components/app/sidebar";
import { getWorkspaces } from "@/lib/api-server";

// `auth.protect()` reads the request, so this segment can never be prerendered.
export const instant = false;

export default async function AppLayout({ children }: LayoutProps<"/app">) {
  // The auth gate for the whole authenticated area. Unauthenticated visitors
  // are redirected to the sign-in page before any data is fetched.
  await auth.protect();

  // The shell still renders if the API is unhappy; the main area reports why.
  const result = await getWorkspaces();

  return (
    <div className="flex min-h-dvh">
      <Sidebar workspaces={result.ok ? result.workspaces : []} />
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}
