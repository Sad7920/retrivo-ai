/**
 * Typed client for the Retrivo backend.
 *
 * The transport takes a token rather than fetching one, so the same code path
 * serves both runtimes: `serverApi()` reads it from Clerk's `auth()` in a
 * server component, `useApi()` reads it from `useAuth()` in the browser.
 *
 * Streaming answers use `fetch` and a `ReadableStream`. `EventSource` cannot
 * send the Clerk bearer token.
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

export type SourceType = "pdf" | "markdown" | "web";

export type DocumentStatus = "pending" | "parsed" | "ready" | "failed";

export type WorkspaceDocument = {
  id: string;
  workspace_id: string;
  name: string;
  source_type: SourceType;
  source_uri: string | null;
  status: DocumentStatus;
  error: string | null;
  page_count: number | null;
  block_count: number;
  chunk_count: number;
  created_at: string;
};

export type Citation = {
  index: number;
  chunk_id: string;
  document_id: string;
  document_name: string;
  source_type: SourceType;
  page_start: number | null;
  page_end: number | null;
  heading_path: string[];
  paragraph_start: number;
  paragraph_end: number;
  text: string;
  source_uri: string | null;
};

export type RetrievedSource = Citation & { score: number };

export type Conversation = {
  id: string;
  workspace_id: string;
  title: string;
  created_at: string;
};

export type MessageRole = "user" | "assistant";

export type TokenUsage = {
  prompt_tokens: number | null;
  completion_tokens: number | null;
};

export type ChatMessage = {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  citations: Citation[] | null;
  latency_ms: number | null;
  token_usage: TokenUsage | null;
  created_at: string;
};

export type RetrievalEvent = {
  conversation_id: string;
  query: string;
  chunks: RetrievedSource[];
};

export type AskStreamEvent =
  | { event: "retrieval"; data: RetrievalEvent }
  | { event: "token"; data: { text: string } }
  | { event: "citations"; data: { citations: Citation[] } }
  | {
      event: "done";
      data: {
        conversation_id: string;
        message_id: string;
        latency_ms: number;
        usage: TokenUsage | null;
        model: string | null;
      };
    }
  | { event: "error"; data: { message: string } };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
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
  signal?: AbortSignal;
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
    signal: options.signal,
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
    const message = detailMessage(payload.detail);
    if (message) return message;
  } catch {
    // Fall through to the generic message below.
  }
  return `Request failed with status ${response.status}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function detailMessage(detail: unknown): string | null {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (isRecord(detail) && typeof detail.message === "string" && detail.message.trim()) {
    return detail.message;
  }
  if (Array.isArray(detail) && isRecord(detail[0]) && typeof detail[0].msg === "string") {
    const message = detail[0].msg;
    if (message.trim()) return message;
  }
  return null;
}

type UploadOptions = {
  onProgress?: (ratio: number) => void;
  signal?: AbortSignal;
};

function uploadForm<T>(
  path: string,
  file: File,
  token: string | null,
  options?: UploadOptions
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE_URL}${path}`);
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) options?.onProgress?.(event.loaded / event.total);
    };

    const fail = (error: unknown) => reject(error);
    xhr.onabort = () => fail(new DOMException("Aborted", "AbortError"));
    xhr.onerror = () => fail(new ApiError(0, "Could not reach the API."));
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(JSON.parse(xhr.responseText) as T);
        return;
      }
      let message = `Request failed with status ${xhr.status}`;
      try {
        const payload = JSON.parse(xhr.responseText) as { detail?: unknown };
        message = detailMessage(payload.detail) ?? message;
      } catch {
        // Keep the status message.
      }
      fail(new ApiError(xhr.status, message));
    };

    options?.signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    if (options?.signal?.aborted) {
      xhr.abort();
      return;
    }

    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  });
}

type SseFrame = { event: string; data: string };

export function drainSse(buffer: string): { events: SseFrame[]; rest: string } {
  const parts = buffer.split("\n\n");
  const rest = parts.pop() ?? "";
  const events: SseFrame[] = [];
  for (const part of parts) {
    const frame = parseFrame(part);
    if (frame) events.push(frame);
  }
  return { events, rest };
}

function parseFrame(part: string): SseFrame | null {
  let event = "message";
  const data: string[] = [];
  for (const line of part.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trim());
  }
  if (data.length === 0) return null;
  return { event, data: data.join("\n") };
}

const ASK_EVENTS = ["retrieval", "token", "citations", "done", "error"] as const;
type AskEventName = (typeof ASK_EVENTS)[number];
const ASK_EVENT_SET = new Set<string>(ASK_EVENTS);

function isAskEventName(event: string): event is AskEventName {
  return ASK_EVENT_SET.has(event);
}

async function readAskStream(
  response: Response,
  onEvent: (event: AskStreamEvent) => void
): Promise<void> {
  if (!response.body) {
    throw new ApiError(response.status, "The answer stream was empty.");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true }).replace(/\r/g, "");
      const drained = drainSse(buffer);
      buffer = drained.rest;
      for (const frame of drained.events) emitAskEvent(frame, onEvent);
    }
    buffer += decoder.decode().replace(/\r/g, "");
    if (buffer.trim()) {
      const drained = drainSse(`${buffer}\n\n`);
      for (const frame of drained.events) emitAskEvent(frame, onEvent);
    }
  } finally {
    reader.releaseLock();
  }
}

function emitAskEvent(frame: SseFrame, onEvent: (event: AskStreamEvent) => void) {
  if (!isAskEventName(frame.event)) return;
  const data: unknown = JSON.parse(frame.data);
  onEvent(decodeAskEvent(frame.event, data));
}

/**
 * Known event names become the discriminated union. Unknown names are dropped
 * by the caller. `retrieval`, `citations`, and `done` keep the parsed object;
 * `retract` (M2.3) and `debug` (M2.5) can be added as another switch arm.
 */
function decodeAskEvent(event: AskEventName, data: unknown): AskStreamEvent {
  if (!isRecord(data)) throw new TypeError(`Malformed ${event} event`);
  switch (event) {
    case "token":
      if (typeof data.text !== "string") throw new TypeError("Malformed token event");
      return { event, data: { text: data.text } };
    case "error":
      if (typeof data.message !== "string") throw new TypeError("Malformed error event");
      return { event, data: { message: data.message } };
    case "citations":
      if (!Array.isArray(data.citations)) throw new TypeError("Malformed citations event");
      return { event, data: { citations: data.citations as Citation[] } };
    case "retrieval":
      return { event, data: data as RetrievalEvent };
    case "done":
      return {
        event,
        data: data as {
          conversation_id: string;
          message_id: string;
          latency_ms: number;
          usage: TokenUsage | null;
          model: string | null;
        },
      };
  }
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

    listDocuments: (workspaceId: string) =>
      request<WorkspaceDocument[]>(`/workspaces/${workspaceId}/documents`, { token }),

    uploadDocument: (workspaceId: string, file: File, options?: UploadOptions) =>
      uploadForm<WorkspaceDocument>(`/workspaces/${workspaceId}/documents`, file, token, options),

    ingestUrl: (workspaceId: string, url: string) =>
      request<WorkspaceDocument>(`/workspaces/${workspaceId}/documents/url`, {
        method: "POST",
        body: { url },
        token,
      }),

    deleteDocument: (id: string) => request<void>(`/documents/${id}`, { method: "DELETE", token }),

    listConversations: (workspaceId: string) =>
      request<Conversation[]>(`/workspaces/${workspaceId}/conversations`, { token }),

    listMessages: (conversationId: string) =>
      request<ChatMessage[]>(`/conversations/${conversationId}/messages`, { token }),

    deleteConversation: (id: string) =>
      request<void>(`/conversations/${id}`, { method: "DELETE", token }),

    askStream: async (
      workspaceId: string,
      body: { question: string; conversation_id?: string | null },
      onEvent: (event: AskStreamEvent) => void,
      signal?: AbortSignal
    ) => {
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
      };
      if (token) headers.Authorization = `Bearer ${token}`;
      const response = await fetch(`${BASE_URL}/workspaces/${workspaceId}/ask?stream=true`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          question: body.question,
          conversation_id: body.conversation_id ?? null,
        }),
        cache: "no-store",
        signal,
      });
      if (!response.ok) throw new ApiError(response.status, await readError(response));
      await readAskStream(response, onEvent);
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
