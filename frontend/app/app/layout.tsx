import { auth } from "@clerk/nextjs/server";

import { AppShell } from "@/components/app/app-shell";
import { getWorkspaces } from "@/lib/api-server";

// `auth.protect()` reads the request, so this segment can never be prerendered.
export const instant = false;

export default async function AppLayout({ children }: LayoutProps<"/app">) {
  // The auth gate for the whole authenticated area. Unauthenticated visitors
  // are redirected to the sign-in page before any data is fetched.
  await auth.protect();

  // The shell still renders if the API is unhappy; the main area reports why.
  const result = await getWorkspaces();

  return <AppShell workspaces={result.ok ? result.workspaces : []}>{children}</AppShell>;
}
