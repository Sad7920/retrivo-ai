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
  vector_score: number | null;
  vector_rank: number | null;
  bm25_score: number | null;
  bm25_rank: number | null;
  fused_score: number | null;
  rerank_score: number | null;
  rerank_rank: number | null;
};

export type RetrievedSource = Citation & { score: number };

export type Conversation = {
  id: string;
  workspace_id: string;
  title: string;
  created_at: string;
};

export type MessageRole = "user" | "assistant";

export type AnswerStatus = "answered" | "refused";

export type RefusalReason =
  | "no_relevant_evidence"
  | "model_declined"
  | "citation_violation"
  | "ungrounded_claims";

export type TokenUsage = {
  prompt_tokens: number | null;
  completion_tokens: number | null;
};

export type RetrievalTrace = {
  embed_ms: number;
  vector_ms: number;
  bm25_ms: number;
  fusion_ms: number;
  rerank_ms: number;
  llm_ms: number;
};

export type RetrievalMode = "vector" | "bm25" | "hybrid";

export type DebugCandidate = {
  chunk_id: string;
  document_id: string;
  document_name: string;
  source_type: SourceType;
  page: number | null;
  page_end: number | null;
  heading: string | null;
  heading_path: string[];
  paragraph_start: number;
  paragraph_end: number;
  snippet: string;
  text: string;
  source_uri: string | null;
  vector_rank: number | null;
  vector_score: number | null;
  bm25_rank: number | null;
  bm25_score: number | null;
  fused_rank: number | null;
  fused_score: number | null;
  rerank_rank: number | null;
  rerank_score: number | null;
  used_in_context: boolean;
};

export type DebugThresholds = {
  refusal_min_score: number;
  citation_uncited_max_share: number;
  k: number;
  rerank: boolean;
};

export type AskDebug = {
  mode: RetrievalMode;
  timings: RetrievalTrace;
  candidates: DebugCandidate[];
  prompt_ref: string;
  model: string | null;
  token_usage: TokenUsage | null;
  status: AnswerStatus;
  refusal_reason: RefusalReason | null;
  thresholds: DebugThresholds;
};

export type ChatMessage = {
  id: string;
  conversation_id: string;
  role: MessageRole;
  content: string;
  status: AnswerStatus | null;
  refusal_reason: RefusalReason | null;
  citations: Citation[] | null;
  latency_ms: number | null;
  token_usage: TokenUsage | null;
  retrieval_trace: RetrievalTrace | null;
  prompt_ref: string | null;
  prompt_hash: string | null;
  debug: AskDebug | null;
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
  | { event: "retract"; data: { text: string; refusal_reason: RefusalReason | null } }
  | {
      event: "done";
      data: {
        conversation_id: string;
        message_id: string;
        latency_ms: number;
        usage: TokenUsage | null;
        model: string | null;
        retrieval_trace: RetrievalTrace;
        status: AnswerStatus;
        refusal_reason: RefusalReason | null;
        prompt_version: string;
        debug?: AskDebug;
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

const ASK_EVENTS = ["retrieval", "token", "retract", "citations", "done", "error"] as const;
export type AskEventName = (typeof ASK_EVENTS)[number];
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
 * by the caller. A debug object on `done` is optional.
 */
export function decodeAskEvent(event: AskEventName, data: unknown): AskStreamEvent {
  if (!isRecord(data)) throw new TypeError(`Malformed ${event} event`);
  switch (event) {
    case "token":
      if (typeof data.text !== "string") throw new TypeError("Malformed token event");
      return { event, data: { text: data.text } };
    case "retract":
      if (typeof data.text !== "string") throw new TypeError("Malformed retract event");
      return { event, data: { text: data.text, refusal_reason: asRefusalReason(data.refusal_reason) } };
    case "error":
      if (typeof data.message !== "string") throw new TypeError("Malformed error event");
      return { event, data: { message: data.message } };
    case "citations":
      if (!Array.isArray(data.citations)) throw new TypeError("Malformed citations event");
      return { event, data: { citations: data.citations.map(asCitation) } };
    case "retrieval":
      return { event, data: asRetrieval(data) };
    case "done":
      return { event, data: asDone(data) };
  }
}

function asRetrieval(data: Record<string, unknown>): RetrievalEvent {
  if (typeof data.conversation_id !== "string" || typeof data.query !== "string" || !Array.isArray(data.chunks)) {
    throw new TypeError("Malformed retrieval event");
  }
  return {
    conversation_id: data.conversation_id,
    query: data.query,
    chunks: data.chunks.map(asRetrievedSource),
  };
}

type DoneData = Extract<AskStreamEvent, { event: "done" }>["data"];

function asDone(data: Record<string, unknown>): DoneData {
  if (
    typeof data.conversation_id !== "string" ||
    typeof data.message_id !== "string" ||
    typeof data.latency_ms !== "number" ||
    !isNullableString(data.model) ||
    typeof data.prompt_version !== "string"
  ) {
    throw new TypeError("Malformed done event");
  }
  const done: DoneData = {
    conversation_id: data.conversation_id,
    message_id: data.message_id,
    latency_ms: data.latency_ms,
    usage: asUsage(data.usage),
    model: data.model,
    retrieval_trace: asTrace(data.retrieval_trace),
    status: asStatus(data.status),
    refusal_reason: asRefusalReason(data.refusal_reason),
    prompt_version: data.prompt_version,
  };
  if (isRecord(data.debug)) {
    done.debug = asDebug(data.debug);
  }
  return done;
}

export function readDebug(value: unknown): AskDebug | null {
  if (value == null) return null;
  try {
    return asDebug(value);
  } catch (error) {
    if (error instanceof TypeError) return null;
    throw error;
  }
}

function asDebug(value: unknown): AskDebug {
  if (!isRecord(value) || !isRetrievalMode(value.mode) || !Array.isArray(value.candidates)) {
    throw new TypeError("Malformed debug payload");
  }
  if (typeof value.prompt_ref !== "string" || !isNullableString(value.model)) {
    throw new TypeError("Malformed debug payload");
  }
  return {
    mode: value.mode,
    timings: asTrace(value.timings),
    candidates: value.candidates.map(asCandidate),
    prompt_ref: value.prompt_ref,
    model: value.model,
    token_usage: asUsage(value.token_usage),
    status: asStatus(value.status),
    refusal_reason: asRefusalReason(value.refusal_reason),
    thresholds: asThresholds(value.thresholds),
  };
}

function asCandidate(value: unknown): DebugCandidate {
  if (!isRecord(value) || !isSourceType(value.source_type) || !isStringList(value.heading_path)) {
    throw new TypeError("Malformed debug candidate");
  }
  if (
    typeof value.chunk_id !== "string" ||
    typeof value.document_id !== "string" ||
    typeof value.document_name !== "string" ||
    typeof value.snippet !== "string" ||
    typeof value.text !== "string" ||
    typeof value.paragraph_start !== "number" ||
    typeof value.paragraph_end !== "number" ||
    typeof value.used_in_context !== "boolean" ||
    !isNullableNumber(value.page) ||
    !isNullableNumber(value.page_end) ||
    !isNullableString(value.heading) ||
    !isNullableString(value.source_uri)
  ) {
    throw new TypeError("Malformed debug candidate");
  }
  return {
    chunk_id: value.chunk_id,
    document_id: value.document_id,
    document_name: value.document_name,
    source_type: value.source_type,
    page: value.page,
    page_end: value.page_end,
    heading: value.heading,
    heading_path: value.heading_path,
    paragraph_start: value.paragraph_start,
    paragraph_end: value.paragraph_end,
    snippet: value.snippet,
    text: value.text,
    source_uri: value.source_uri,
    vector_rank: asNullableRank(value.vector_rank),
    vector_score: asNullableRank(value.vector_score),
    bm25_rank: asNullableRank(value.bm25_rank),
    bm25_score: asNullableRank(value.bm25_score),
    fused_rank: asNullableRank(value.fused_rank),
    fused_score: asNullableRank(value.fused_score),
    rerank_rank: asNullableRank(value.rerank_rank),
    rerank_score: asNullableRank(value.rerank_score),
    used_in_context: value.used_in_context,
  };
}

function asThresholds(value: unknown): DebugThresholds {
  if (
    !isRecord(value) ||
    typeof value.refusal_min_score !== "number" ||
    typeof value.citation_uncited_max_share !== "number" ||
    typeof value.k !== "number" ||
    typeof value.rerank !== "boolean"
  ) {
    throw new TypeError("Malformed debug thresholds");
  }
  return {
    refusal_min_score: value.refusal_min_score,
    citation_uncited_max_share: value.citation_uncited_max_share,
    k: value.k,
    rerank: value.rerank,
  };
}

function asNullableRank(value: unknown): number | null {
  if (!isNullableNumber(value)) throw new TypeError("Malformed debug candidate");
  return value;
}

function isRetrievalMode(value: unknown): value is RetrievalMode {
  return value === "vector" || value === "bm25" || value === "hybrid";
}

const REFUSAL_REASONS: readonly RefusalReason[] = [
  "no_relevant_evidence",
  "model_declined",
  "citation_violation",
  "ungrounded_claims",
];

function asStatus(value: unknown): AnswerStatus {
  if (value === "answered" || value === "refused") return value;
  throw new TypeError("Malformed answer status");
}

function isRefusalReason(value: unknown): value is RefusalReason {
  return typeof value === "string" && REFUSAL_REASONS.some((reason) => reason === value);
}

function asRefusalReason(value: unknown): RefusalReason | null {
  if (value === null) return null;
  if (isRefusalReason(value)) return value;
  throw new TypeError("Malformed refusal reason");
}

function asStageMs(value: unknown): number {
  if (typeof value !== "number" || value < 0) throw new TypeError("Malformed retrieval trace");
  return value;
}

function asTrace(value: unknown): RetrievalTrace {
  if (!isRecord(value)) throw new TypeError("Malformed retrieval trace");
  return {
    embed_ms: asStageMs(value.embed_ms),
    vector_ms: asStageMs(value.vector_ms),
    bm25_ms: asStageMs(value.bm25_ms),
    fusion_ms: asStageMs(value.fusion_ms),
    rerank_ms: asStageMs(value.rerank_ms),
    llm_ms: asStageMs(value.llm_ms),
  };
}

function asUsage(value: unknown): TokenUsage | null {
  if (value === null) return null;
  if (
    !isRecord(value) ||
    !isNullableNumber(value.prompt_tokens) ||
    !isNullableNumber(value.completion_tokens)
  ) {
    throw new TypeError("Malformed token usage");
  }
  return {
    prompt_tokens: value.prompt_tokens,
    completion_tokens: value.completion_tokens,
  };
}

function asRetrievedSource(value: unknown): RetrievedSource {
  return { ...asCitation(value), score: asScore(value) };
}

function asScore(value: unknown): number {
  if (!isRecord(value) || typeof value.score !== "number") throw new TypeError("Malformed source");
  return value.score;
}

function asCitation(value: unknown): Citation {
  if (!isRecord(value) || !isSourceType(value.source_type) || !isStringList(value.heading_path)) {
    throw new TypeError("Malformed citation");
  }
  if (
    typeof value.index !== "number" ||
    typeof value.chunk_id !== "string" ||
    typeof value.document_id !== "string" ||
    typeof value.document_name !== "string" ||
    !isNullableNumber(value.page_start) ||
    !isNullableNumber(value.page_end) ||
    typeof value.paragraph_start !== "number" ||
    typeof value.paragraph_end !== "number" ||
    typeof value.text !== "string" ||
    !isNullableString(value.source_uri)
  ) {
    throw new TypeError("Malformed citation");
  }
  return {
    index: value.index,
    chunk_id: value.chunk_id,
    document_id: value.document_id,
    document_name: value.document_name,
    source_type: value.source_type,
    page_start: value.page_start,
    page_end: value.page_end,
    heading_path: value.heading_path,
    paragraph_start: value.paragraph_start,
    paragraph_end: value.paragraph_end,
    text: value.text,
    source_uri: value.source_uri,
    vector_score: asOptionalScore(value.vector_score),
    vector_rank: asOptionalScore(value.vector_rank),
    bm25_score: asOptionalScore(value.bm25_score),
    bm25_rank: asOptionalScore(value.bm25_rank),
    fused_score: asOptionalScore(value.fused_score),
    rerank_score: asOptionalScore(value.rerank_score),
    rerank_rank: asOptionalScore(value.rerank_rank),
  };
}

function asOptionalScore(value: unknown): number | null {
  if (value === undefined || value === null) return null;
  if (typeof value === "number") return value;
  throw new TypeError("Malformed citation");
}

function isSourceType(value: unknown): value is SourceType {
  return value === "pdf" || value === "markdown" || value === "web";
}

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isNullableNumber(value: unknown): value is number | null {
  return value === null || typeof value === "number";
}

function isNullableString(value: unknown): value is string | null {
  return value === null || typeof value === "string";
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
      body: {
        question: string;
        conversation_id?: string | null;
        k?: number;
        mode?: RetrievalMode;
        rerank?: boolean;
        debug?: boolean;
      },
      onEvent: (event: AskStreamEvent) => void,
      signal?: AbortSignal
    ) => {
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
        "Content-Type": "application/json",
      };
      if (token) headers.Authorization = `Bearer ${token}`;
      const params = new URLSearchParams({ stream: "true" });
      if (body.debug) params.set("debug", "true");
      const payload: Record<string, unknown> = {
        question: body.question,
        conversation_id: body.conversation_id ?? null,
      };
      if (body.k != null) payload.k = body.k;
      if (body.mode != null) payload.mode = body.mode;
      if (body.rerank != null) payload.rerank = body.rerank;
      const response = await fetch(`${BASE_URL}/workspaces/${workspaceId}/ask?${params}`, {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
        cache: "no-store",
        signal,
      });
      if (!response.ok) throw new ApiError(response.status, await readError(response));
      await readAskStream(response, onEvent);
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
