import { clerkMiddleware } from "@clerk/nextjs/server";

// Next.js 16 reads this file as `proxy.ts`; on 15 and below the same contents
// live in `middleware.ts`.
//
// Clerk still requires the middleware to run, but the auth gate itself lives on
// the resource: `app/app/layout.tsx` calls `auth.protect()`. Path-matching in
// middleware (`createRouteMatcher`) is deprecated because the matcher can
// diverge from how Next actually routes a request, leaving a protected page
// reachable. See docs/decisions.md.
export default clerkMiddleware();

export const config = {
  matcher: [
    // Skip Next.js internals and static files, unless found in search params.
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
    "/__clerk/(.*)",
  ],
};
