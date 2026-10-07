import { Show } from "@clerk/nextjs";
import Link from "next/link";
import { Suspense } from "react";

import { Wordmark } from "@/components/retrivo/wordmark";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";

const LINKS = [
  { href: "#how-it-works", label: "How it works" },
  { href: "#pipeline", label: "Pipeline" },
];

function SignInButton() {
  return (
    <Button asChild size="sm">
      <Link href="/sign-in">Sign in</Link>
    </Button>
  );
}

export function LandingNav() {
  return (
    <div className="pointer-events-none fixed inset-x-0 top-4 z-50 flex justify-center px-4">
      <nav className="frosted pointer-events-auto flex items-center gap-2 rounded-pill border border-border px-3 py-2 shadow-card">
        <Wordmark className="px-2" />

        <ul className="hidden items-center gap-1 sm:flex">
          {LINKS.map((link) => (
            <li key={link.href}>
              <Link
                href={link.href}
                className="rounded-pill px-3 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-veil hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
              >
                {link.label}
              </Link>
            </li>
          ))}
        </ul>

        <div className="ml-1 flex items-center gap-1">
          <ThemeToggle />
          <Suspense fallback={<SignInButton />}>
            <Show when="signed-in" fallback={<SignInButton />}>
              <Button asChild size="sm">
                <Link href="/app">Open app</Link>
              </Button>
            </Show>
          </Suspense>
        </div>
      </nav>
    </div>
  );
}
