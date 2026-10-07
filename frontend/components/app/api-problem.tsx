import type { WorkspacesResult } from "@/lib/api-server";

function Code({ children }: { children: React.ReactNode }) {
  return <span className="font-mono text-xs">{children}</span>;
}

/**
 * Explains an API failure in terms of the thing to go and check. "Something
 * went wrong" sends you reading the wrong log.
 */
export function ApiProblem({ result }: { result: Extract<WorkspacesResult, { ok: false }> }) {
  return (
    <div className="rounded-card border border-warning-border bg-warning-tint p-4">
      <p className="text-sm text-foreground">
        {result.reason === "unreachable" ? (
          <>
            The API is not reachable. Start the backend with{" "}
            <Code>uv run uvicorn app.main:app --reload</Code> and reload this page.
          </>
        ) : result.status === 503 ? (
          <>
            The API cannot reach Clerk to verify your session. Check <Code>CLERK_JWKS_URL</Code> in{" "}
            <Code>backend/.env</Code> and the backend log.
          </>
        ) : result.status === 401 ? (
          <>
            The API rejected your session. Check that <Code>CLERK_ISSUER</Code> in{" "}
            <Code>backend/.env</Code> matches your Clerk instance, then restart the backend.
          </>
        ) : (
          <>
            The API answered with status <Code>{result.status}</Code>. Check the backend log.
          </>
        )}
      </p>
    </div>
  );
}
