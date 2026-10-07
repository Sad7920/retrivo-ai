import "server-only";

import { auth } from "@clerk/nextjs/server";
import { cache } from "react";

import { ApiError, createApiClient, type Workspace } from "./api";

/** API client for server components, carrying the current Clerk session token. */
export async function serverApi() {
  const { getToken } = await auth();
  return createApiClient(await getToken());
}

export type WorkspacesResult =
  | { ok: true; workspaces: Workspace[] }
  /** The API answered and refused the request. */
  | { ok: false; reason: "rejected"; status: number }
  /** Nothing answered at all. */
  | { ok: false; reason: "unreachable" };

/**
 * The sidebar and the workspace grid both need this list. `cache()` collapses
 * them into a single request per render: the transport sends `no-store`, which
 * opts out of Next's own fetch deduplication.
 *
 * Failures are returned rather than thrown so the shell still renders when the
 * API is down, and so each caller can explain which half is broken.
 */
export const getWorkspaces = cache(async (): Promise<WorkspacesResult> => {
  try {
    return { ok: true, workspaces: await (await serverApi()).listWorkspaces() };
  } catch (error) {
    if (error instanceof ApiError) {
      return { ok: false, reason: "rejected", status: error.status };
    }
    return { ok: false, reason: "unreachable" };
  }
});
