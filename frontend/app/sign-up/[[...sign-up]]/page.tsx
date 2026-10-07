import { SignUp } from "@clerk/nextjs";
import { Suspense } from "react";

export const metadata = { title: "Sign up — Retrivo AI" };

export default function SignUpPage() {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background px-6 py-16">
      <div className="w-full max-w-sm">
        {/* Clerk's widget resolves its own routing in the browser. */}
        <Suspense fallback={<AuthCardSkeleton />}>
          <SignUp />
        </Suspense>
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
