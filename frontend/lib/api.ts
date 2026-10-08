/**
 * Typed client for the Retrivo backend.
 *
 * The transport takes a token rather than fetching one, so the same code path
 * serves both runtimes: `serverApi()` reads it from Clerk's `auth()` in a
 * server component, `useApi()` reads it from `useAuth()` in the browser.
 */

export type Workspace = {
  id: string;
  name: string;
  created_at: string;
  updated_at: string;
};

export type CurrentUser = {
  id: string;
  clerk_user_id: string;
  email: string | null;
  created_at: string;
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The 409 message is the same for create and rename. */
export function workspaceWriteError(cause: unknown, fallback: string): string {
  return cause instanceof ApiError && cause.status === 409
    ? "You already have a workspace with that name."
    : fallback;
}

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  token: string | null;
  /** Server components opt out of caching; the browser never caches these. */
  cache?: RequestCache;
};

async function request<T>(path: string, options: RequestOptions): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  const response = await fetch(`${BASE_URL}${path}`, {
    method: options.method ?? "GET",
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    cache: options.cache ?? "no-store",
  });

  if (!response.ok) {
    throw new ApiError(response.status, await readError(response));
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: unknown };
    if (typeof payload.detail === "string") return payload.detail;
  } catch {
    // Fall through to the generic message below.
  }
  return `Request failed with status ${response.status}`;
}

/** The endpoint surface, bound to a token. */
export function createApiClient(token: string | null) {
  return {
    getMe: () => request<CurrentUser>("/me", { token }),

    listWorkspaces: () => request<Workspace[]>("/workspaces", { token }),

    createWorkspace: (name: string) =>
      request<Workspace>("/workspaces", { method: "POST", body: { name }, token }),

    renameWorkspace: (id: string, name: string) =>
      request<Workspace>(`/workspaces/${id}`, { method: "PATCH", body: { name }, token }),

    deleteWorkspace: (id: string) =>
      request<void>(`/workspaces/${id}`, { method: "DELETE", token }),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
