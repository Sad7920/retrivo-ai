import { Suspense } from "react";

/**
 * The frame both Clerk widgets sit in. The widget resolves its own routing in
 * the browser, so it streams in behind a skeleton that holds the layout steady.
 */
export function AuthPage({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background px-6 py-16">
      <div className="w-full max-w-sm">
        <Suspense fallback={<AuthCardSkeleton />}>{children}</Suspense>
      </div>
    </main>
  );
}

function AuthCardSkeleton() {
  return (
    <div
      aria-hidden
      className="h-96 rounded-dialog border border-border bg-surface shadow-card dark:border-border-strong"
    />
  );
}
