# Decision log

Short records of choices that were ambiguous at the time. Newest last. Each entry
states the context, the decision, and what it costs us.

---

## 2026-10-07 — M1.1: Synchronous SQLAlchemy instead of async

**Context.** SQLAlchemy 2.0 supports both a synchronous and an asyncio engine.
FastAPI can drive either. M1.1 only needs workspace CRUD; later milestones add
ingestion, which is CPU-bound (parsing, embedding) rather than IO-bound.

**Decision.** Use the synchronous engine with `psycopg` 3 (`postgresql+psycopg://`).
FastAPI runs synchronous dependencies and path operations in a threadpool, so this
does not block the event loop.

**Cost.** If a later milestone needs thousands of concurrent DB-bound requests we
would have to migrate. That is not a realistic load for this project, and the
migration is mechanical. The simpler engine keeps `/eval` able to import the same
session helpers without an event loop.

---

## 2026-10-07 — M1.1: Dialect-neutral UUID columns, generated in Python

**Context.** Postgres can generate UUIDs server-side with `gen_random_uuid()`, but
the backend test suite runs against SQLite so that `pytest` needs no database.

**Decision.** Use the generic `sqlalchemy.Uuid` type (renders as `UUID` on Postgres,
`CHAR(32)` on SQLite) with `default=uuid.uuid4` evaluated in Python rather than a
server default.

**Cost.** Rows inserted by raw SQL outside the ORM must supply their own id. We do
not do that anywhere. In exchange, one set of models and one migration serve both
Postgres and SQLite, and tests stay fast and hermetic.

---

## 2026-10-07 — M1.1: Clerk tokens verified with PyJWT + JWKS, not the Clerk Python SDK

**Context.** Clerk ships `clerk-backend-api` for Python, which offers
`authenticate_request()`. The alternative is verifying the JWT directly.

**Decision.** Verify directly with PyJWT and a cached `PyJWKClient` pointed at the
instance's `/.well-known/jwks.json`. We check the RS256 signature, `iss` against
`CLERK_ISSUER`, `exp`/`nbf`, and — per Clerk's manual-verification guidance — the
`azp` claim against the allowed frontend origins when the claim is present.

**Cost.** We own a small amount of verification code and must track Clerk's claim
format ourselves. In exchange the backend has one lightweight dependency instead of
Clerk's full generated API client, and the auth path has no runtime coupling to a
vendor SDK — the same reasoning behind keeping Gemini behind an `LLMClient`
interface.

---

## 2026-10-07 — M1.1: Route protection lives on the resource, not in middleware

**Context.** The milestone asked for "Clerk middleware protecting everything except
`/`, `/sign-in`, `/sign-up`". The idiomatic way to write that used to be
`createRouteMatcher()` inside `clerkMiddleware()`. The installed SDK
(`@clerk/nextjs` 7.9, Core 3) logs a deprecation warning for it and points at a
migration guide.

**Decision.** Keep `clerkMiddleware()` in `frontend/proxy.ts` — Clerk still
requires it — but move the gate to the resource: `app/app/layout.tsx` calls
`await auth.protect()`. The net effect is the same, since `/app/*` is the entire
authenticated area, and `/`, `/sign-in`, `/sign-up` and `/dev/design` are
everything else.

**Cost.** A new protected area has to remember its own `auth.protect()` call
rather than inheriting protection from a central list. Clerk's reasoning for the
deprecation is that this is the safer failure mode: a middleware path matcher can
silently diverge from how Next.js actually routes a request and leave a page
reachable, whereas a missing resource check is visible in the file that serves the
data.

---

## 2026-10-07 — M1.1: `/dev/design` is public in development and absent in production

**Context.** The design system page has to be reachable to be useful as a visual
test, but it must not ship.

**Decision.** `/dev/design` sits outside the authenticated `/app` tree, so it needs
no sign-in, and the page itself calls `notFound()` when
`process.env.NODE_ENV === 'production'`.

**Cost.** The route exists in the production bundle as a prerendered 404. A
build-time exclusion would be cleaner but needs extra configuration for no
practical gain.

---

## 2026-10-07 — M1.1: Workspace list fetched server-side, mutations client-side

**Context.** The typed API client has to attach a Clerk token. Clerk exposes the
token through `await auth()` on the server and `useAuth().getToken()` on the client.

**Decision.** `lib/api.ts` exports a transport that takes a token, plus two thin
wrappers: `serverApi()` for server components (used for the workspace list) and
`useApi()` for client components (used for create, rename and delete). Mutations
call `router.refresh()` so the server component re-fetches.

**Cost.** Two entry points into one client instead of one. This keeps pages as
server components by default, which the project rules ask for, while mutations stay
interactive.

---

## 2026-10-07 — M1.1: JWKS fetch pins certifi, and an unreachable JWKS is 503

**Context.** Every authenticated request was answered with 401 on a machine where
the token was perfectly valid. The cause was two layers deep. PyJWT fetches the
JWKS with `urllib`, which uses the interpreter's default trust store, and the
python.org macOS builds ship without one, so the TLS handshake failed with
`CERTIFICATE_VERIFY_FAILED`. PyJWT wraps that in `PyJWKClientConnectionError`,
which subclasses `PyJWTError` — so our one `except jwt.PyJWTError` turned an
outage on our side into "your session is invalid" on the caller's side.

**Decision.** `PyJWKClient` is constructed with an explicit
`ssl.create_default_context(cafile=certifi.where())` and a 5 second timeout, and
`certifi` is a declared runtime dependency rather than a transitive one.
`PyJWKClientConnectionError` is caught before the generic handler and raises 503
with an `ERROR` log carrying the URL and the underlying message; only genuine
token failures raise 401.

**Cost.** One more direct dependency, and the auth path now has two failure
exits instead of one. Worth it: the status code is the first thing anyone reads
when debugging auth, and pointing it at the wrong half of the system cost real
time here. `tests/test_auth.py::test_unreachable_jwks_is_503_not_401` pins it.

---

## 2026-10-08 — M1.2: `document_blocks` table next to `documents`

**Context.** The milestone listed columns for `documents` and a `GET /documents/{id}/blocks` inspection endpoint, but not a table for the blocks themselves. Status becomes `parsed` after the background task, so the parse output has to live somewhere.

**Decision.** Add `document_blocks` (ordinal, text, page, paragraph_index, heading_path JSON, source_uri) with `ON DELETE CASCADE` from `documents`. The GET endpoint reads this table. Chunking in a later milestone can consume the same rows or replace them; we are not inventing a chunk schema now.

**Cost.** One extra table in M1.2. Without it the inspection endpoint and the `parsed` status would have nowhere to put citation metadata.

---

## 2026-10-08 — M1.2: VARCHAR enums, not native Postgres ENUM

**Context.** `source_type` and `status` are closed sets. Native Postgres enums are awkward to migrate and SQLite cannot store them, which would split the test database from Neon.

**Decision.** Store the values as VARCHAR via SQLAlchemy `Enum(..., native_enum=False)` and keep generating ids in Python, same dialect-neutral stance as M1.1.

**Cost.** The database will not reject an unknown string inserted by raw SQL. Application code is the only writer.

---

## 2026-10-08 — M1.2: URL uniqueness is the canonical URL, not fetched bytes

**Context.** File uploads are deduplicated by SHA-256 of the bytes. URL ingest parses in a background task, so the content hash is not known at insert time. Hashing after fetch would mean a `pending` row that can then collide and fail.

**Decision.** Hash the canonical URL (scheme/host lowercased, fragment stripped) at insert. Re-submitting the same URL in a workspace is 409. Two URLs that happen to serve identical HTML are allowed.

**Cost.** We will re-fetch a page that moved to a new URL. We will not treat mirror URLs as duplicates. Both are the simpler behaviour.

---

## 2026-10-08 — M1.2: SSRF is resolve-and-check, not IP-pinned connect

**Context.** A thorough SSRF defence pins the resolved IP on the TCP connection so DNS cannot change between the check and the request (DNS rebinding). Pinning an IP while keeping TLS hostname verification needs a custom transport.

**Decision.** Reject anything that is not globally routable after `getaddrinfo`, re-check every redirect hop, and connect with httpx as usual. Tests cover localhost, link-local and RFC1918 literals.

**Cost.** A resolver that answers a public A record first and a private one on the second lookup could still sneak through. Honest residual risk for a portfolio project; IP pinning can land later without changing the API.

---

## 2026-10-09 — M1.3: Chunk ids are a content hash, and re-ingest keeps block ids

**Context.** Chunks need a stable primary key so indexing a document twice does not duplicate rows, and citations can point at the same chunk after a retry. A random UUID would change every run.

**Decision.** The chunk id is the SHA-256 of the document id plus the chunk text, heading, page range, paragraph range, and source block ids. Re-ingest updates `document_blocks` in place by ordinal, so those block ids stay put when the parse is unchanged. Chroma `add` upserts on that id. The hash includes the document id so two workspaces can hold the same paragraph without colliding.

**Cost.** Editing a block changes every later chunk id that includes it. That is the right outcome: the citation target changed. A tokenizer change would also change ids, which forces a re-index.

---

## 2026-10-09 — M1.3: Chroma stores our vectors in cosine space

**Context.** Chroma can embed on write with its default ONNX model. We already embed with BGE, and the milestone asks for cosine space and a similarity score.

**Decision.** Collections are created with `embedding_function=None` and `hnsw.space=cosine`, one collection per workspace (`w` plus the workspace UUID hex). `VectorStore.query` returns `1 - distance`, so a higher score is a closer chunk. Metadata that Chroma cannot store as a list (`heading_path`) is JSON text; `page_start` is omitted when the chunk has no page.

**Cost.** We own the embedding step, including the first-run Hugging Face download. Chroma will not re-embed if we forget to pass vectors; the call fails instead of silently using another model.

---

## 2026-10-09 — M1.3: `parsed` is committed before `ready`

**Context.** Embedding can fail after a parse has already succeeded (model download, out of memory). The milestone's final status is `ready`, but the blocks are useful on their own.

**Decision.** The background task commits `parsed` and the blocks first, then chunks, embeds, writes Chroma and `chunks`, and commits `ready`. An indexing error sets `failed` and leaves the blocks in place. `chunks.heading_path` is JSONB on Postgres and JSON on SQLite, same dialect-neutral stance as M1.1.

**Cost.** A crash between the Chroma write and the Postgres commit can leave vectors without chunk rows until the task runs again. Search ignores a vector whose chunk row is missing. Re-running ingestion deletes and rewrites both sides.

---

## 2026-10-09 — M1.3: Code blocks are flagged in memory, not in a column

**Context.** The chunker must keep fenced code intact instead of splitting on periods. The parsed block is the natural place to remember that, and the chunks table in the milestone has no such column.

**Decision.** `ParsedBlock.is_code` is set by the markdown parser and read by the pipeline while the parse result is still in memory. It is not stored on `document_blocks`. A code block under 800 tokens stays one piece; a longer one is split on tokens, not sentences. Prose over the max is split on `.`/`!`/`?` plus whitespace first. Abbreviations can break early; the token window is the backstop.

**Cost.** Anything that chunks from the database alone, without re-parsing, cannot tell code from prose. The ingestion task always re-parses, so the flag is present on the path that writes chunks.

---

## 2026-10-09 — M1.4: Gemini retries live in our client, and history is only a rewrite

**Context.** `google-genai` 2.29 retries only when `HttpRetryOptions` is set, and `HttpOptions.timeout` is milliseconds. The ask endpoint also had to use prior turns somehow. Stuffing the whole transcript into the answer prompt would change what gets retrieved.

**Decision.** Disable the SDK retry (`attempts=1`) and retry 429/5xx here with exponential backoff and jitter. A 429 that survives that becomes `LLMRateLimitError` and a 429 response whose body is the fixed sentence, never the provider payload. Conversation history is sent only to a short rewrite call that turns a follow-up into a standalone query; retrieval and the answer prompt both use that query. The answer and rewrite instructions stay as constants in `app/rag/prompts.py` until M2.4. If nothing is retrieved, the API returns "I do not have enough evidence to answer that." and does not call the model.

**Cost.** We own the retry loop, and a follow-up costs a second model call. The answer model does not see the earlier wording, so a rewrite that drops a detail will retrieve the wrong chunks.

---

## 2026-10-09 — Default Gemini model is gemini-3.8-flash

**Context.** A live ask returned 404. The provider body says `models/gemini-2.5-flash` is no longer available to new users and names `models/gemini-3.8-flash` as the replacement. `generate_content` on that model still works with the existing client.

**Decision.** The default `GEMINI_MODEL` is `gemini-3.8-flash`. An explicit env value still overrides it.

**Cost.** Anyone who pinned `gemini-2.5-flash` in `.env` will keep getting that 404 until they change it.

---

## 2026-10-09 — M1.5: Answers stream with fetch, and the open chat lives in the query string

**Context.** The ask endpoint streams server-sent events, but the browser's `EventSource` cannot set an `Authorization` header, and the API only accepts a Clerk bearer token. Conversations already persist on the server. The UI also had to show upload progress, which `fetch` does not report.

**Decision.** Stream with `fetch` and a `ReadableStream`, and parse the `event:` / `data:` frames locally. The open conversation is `?c=` on the workspace URL, so a refresh reloads that thread. File upload uses `XMLHttpRequest` so the dialog can show progress. `pending` and `parsed` reuse the processing badge (spinner, muted tint) with their own labels. When the stored answer is exactly "I do not have enough evidence to answer that.", the UI shows the amber refusal card; the closest passages are the chunks from the `retrieval` event, which are not stored on the message, so they are only present for the live turn.

**Cost.** A second client transport exists beside `fetch` for uploads. After a refresh, a refusal no longer lists the closest passages unless the user asks again.

---

## 2026-10-09 — Assistant answers render as Markdown

**Context.** The model writes lists and emphasis (`* **Architecture:**`), and the answer view printed that source in one `<p>`. Citation markers like `[1][2]` are also markdown reference-link syntax, so a parser can swallow them.

**Decision.** Render assistant text with `react-markdown` and `remark-gfm`. Markers are replaced with sentinels before parsing and turned back into citation chips afterwards. Fenced code keeps the original `[n]` text. Headings inside an answer stay Inter at 18px or below, weight 500.

**Cost.** A half-finished `**` while tokens are still streaming can flash as raw asterisks until the closing marker arrives.

---

## 2026-10-10 — M2.1: BM25 tokens keep the identifier and also split it

**Context.** Keyword search has to find `getServerSideProps` exactly, and still match when the query says "server" or "props". A whitespace tokenizer misses the exact identifier. A camel-only split loses it.

**Decision.** Lowercase, then take identifier tokens, including dotted names (`next.config.js`) and flags (`--watch`). Emit the whole token and the pieces from camelCase, underscores, dots, and dashes. Drop a small closed-class list: a, an, the, and, or, of, to, in, for, on, with, is, are, was, were, be, by, at, from, as, that, this, it, its, into. Pieces that are stopwords are dropped too, so `toString` becomes `tostring` and `string`. No stemming. BM25 ignores a chunk whose score is 0, so a paraphrase with no shared token does not enter the keyword list. `rank_bm25`'s Okapi variant can score an exact match below zero when the corpus is one chunk, because every idf is negative and its floor is a fraction of that negative mean. Non-positive idf values are raised to the variant's epsilon (0.25) so a lone chunk still matches.

The BM25 index is an in-memory `BM25Okapi` built from a list of chunks, so eval can construct it without Postgres. A per-workspace version counter is incremented after an ingest or delete commits. The next query rebuilds. `score` on a hit stays the number that mode ranked by (cosine, BM25, or RRF). `vector_score`, `vector_rank`, `bm25_score`, `bm25_rank`, and `fused_score` are optional and null when that stage did not return the chunk. RRF uses 1-based ranks and `1 / (k + rank)` with k = 60.

**Cost.** `rooftop` does not match `roof`. A query that is already reading chunks when an ingest commits can answer once from the previous index; the following query rebuilds.

---

## 2026-10-12 — M2.2: Re-rank the fused list, and keep going if the model is missing

**Context.** Hybrid search returns a fused top-k. A cross-encoder can reorder that list, but the weights are another download and the stage has to be skippable for later evals. The ask depth was already `RETRIEVAL_K` (default 5), and the milestone also asks for a `FINAL_K`.

**Decision.** After hybrid fusion, score `RERANK_CANDIDATES` passages (default 24, the middle of the requested 20-30) with `cross-encoder/ms-marco-MiniLM-L-6-v2`. `RERANK_MODEL` swaps in `BAAI/bge-reranker-base`; both are one-logit scorers. `predict` is called with an identity activation so the logit stays raw, and the chunk stores `sigmoid(logit)` as `rerank_score` plus a 1-based `rerank_rank`. Vector, BM25, and fused scores stay on the chunk. `/ask` keeps `FINAL_K` chunks (default 5) unless the request passes `k`. `rerank: false` on the request, or `RERANK_ENABLED=false`, skips the stage and leaves fused order. Vector and BM25 modes do not re-rank. A load or scoring error is logged and the request continues on fused order. Stage milliseconds live on `RetrievalTrace`, go out on the `done` event, and are stored on the assistant message as `retrieval_trace`. `llm_ms` is the answer call only, not the follow-up rewrite. `RETRIEVAL_K` still loads so an old env file does not break, but `/ask` does not read it.

**Cost.** The first re-ranked query downloads the cross-encoder. `RETRIEVAL_K` in an existing `.env` no longer changes ask depth; set `FINAL_K`. A passage the fusion never placed in the candidate pool cannot be rescued by the re-ranker.

---

## 2026-10-13 — M2.3: Refuse in cheap layers, then validate citations

**Context.** "I don't have enough evidence" has to be a normal outcome, and the Gemini free tier cannot afford a model call on every question. The previous path only refused when retrieval returned nothing, and it stored the same sentence the model was told to say.

**Decision.** Four checks, in order. The retrieval gate refuses with `no_relevant_evidence` when there are no hits, or when the top re-rank sigmoid is below `REFUSAL_MIN_SCORE` (default 0.15). A hit list that was not re-ranked has no sigmoid, so vector, BM25, and `rerank: false` only refuse when the list is empty. The answer prompt tells the model to output exactly `INSUFFICIENT_EVIDENCE`; that, a trailing period, or a blank completion is `model_declined`. Citation checking then ignores markdown headings, a fixed list of whole-sentence transitions, and fenced code. If the share of remaining sentences without a valid `[n]` is above `CITATION_UNCITED_MAX_SHARE` (default 0), `CITATION_POLICY` is `refuse` (default) or `strip`. Stripping that leaves no cited sentence refuses. `GROUNDING_CHECK_ENABLED` (default false) is a second call that must return `{supported, unsupported_claims}`. Bad JSON or a failed call keeps the answer and is logged. `llm_ms` includes that call and the answer call, not the follow-up rewrite.

Every refusal stores and returns the same sentence: "I don't have enough evidence in the provided documents to answer this." The JSON body also includes up to three `closest_sources`, labeled "related but insufficient". `status` and `refusal_reason` are on the JSON body, the `done` event, and the assistant message. User messages leave both null. After tokens have already been sent, a later refusal or a strip emits `retract` so the client replaces the streamed text. A gate refusal does not: the model was not called, and the refusal sentence is the only token. `scripts/calibrate_threshold.py` scores a JSONL of `{question, answerable}` against a markdown corpus and prints a suggested threshold. When the two score ranges do not overlap, the suggestion is the midpoint of the gap.

**Cost.** A follow-up still spends a rewrite call before the gate can refuse. Closest passages are not stored on the message, so a refreshed refusal card has the sentence and not the passages. Raising `CITATION_UNCITED_MAX_SHARE` allows answered text with some uncited sentences. The default 0.15 is a starting point until the calibration script is run on a real corpus.

---

## 2026-10-13 — M2.4: Prompts are files, and the answer prompt is what gets recorded

**Context.** The answer, rewrite, and grounding instructions were constants in `app/rag/prompts.py`. Comparing two wordings meant a code change, and a stored answer did not say which wording produced it.

**Decision.** Each prompt is a YAML file under `/prompts` (`answer.v1.yaml`, `query_rewrite.v1.yaml`, `grounding_check.v1.yaml`). `prompts/manifest.yaml` names the active version. `PROMPT_OVERRIDES=answer=v2` replaces a manifest entry for the process. `answer.v2.yaml` exists and is not active. Temperature and `max_output_tokens` live in the file's `model_params`, so an override can change them without a code edit. The loader checks the file at startup: missing, malformed, a template name that was not declared, or a declared name that no template uses. `get_prompt(id).ref` is `answer@v1`. `content_hash` is the sha256 of the file bytes.

The assistant message stores that ref and hash, including when a refusal never calls the model, because the answer prompt was still the one selected. User messages leave both columns null. `/ask` and the SSE `done` event return `prompt_version` as the version token (`v1`), not the full ref. The rewrite and grounding prompts are not stored on the message. `SENTINEL` and the refusal sentence stay in Python: the checker compares against them, and the answer file contains the same sentinel word. History clipping for the rewrite stays in Python; the user template only formats the lines.

**Cost.** The sentinel word is written in two places. A prompt that is not the active version is not checked until something selects it. The hash changes when the file's bytes change, including a changelog edit that does not change the instructions. A checkout that rewrites newlines (CRLF versus LF) also changes the hash, because the digest is the raw file bytes.

---

## 2026-10-14 — M2.4 cleanup: sandbox the template environment

**Context.** The loader compiled prompt files with Jinja's default environment. A prompt file is trusted repo content, but the templates interpolate user questions and chunk text, and Jinja attribute lookup can walk out of a plain environment into Python objects.

**Decision.** Render with `SandboxedEnvironment` and `StrictUndefined`. User text stays a template variable. `RenderedPrompt` carries `ref` and `content_hash` beside the messages and `model_params`. Startup logs each active ref and hash, and logs a warning when `PROMPT_OVERRIDES` selects a file. The hash algorithm stays sha256 of the file bytes. `SENTINEL` and the refusal sentence stay in `app/rag/prompts.py`, because the checker compares against those constants.

---

## 2026-10-14 — M2.5: Store the retrieval trace, and return it only when asked

**Context.** An engineer needs to see how a chunk moved from vector search through BM25, fusion, and re-rank, and a refusal has to stay a calm card after a refresh. The live `done` event already had stage timings. Closest passages were only on the JSON body of that request.

**Decision.** Every assistant message stores a `debug` JSON object. `/ask` and the SSE `done` event include it only when the request passes `debug=true`. The message list always returns the stored copy, because that route is already limited to the owner; a stranger's ask is 404 before any payload is built. User messages leave the column null. `used_in_context` is true only when the model was called and the chunk was in the prompt. A gate refusal therefore marks every candidate false.

Fusion writes a 1-based `fused_rank` onto each returned hit so a later re-rank, which replaces the list, does not drop it. The re-ranker scores the whole fused pool. `chunks` stays the top `k` that go into the prompt. `candidates` on the retrieval result is that full pool, with or without re-rank scores. Thresholds stored with the trace are `refusal_min_score`, `citation_uncited_max_share`, the requested `k`, and whether re-rank was attempted. Each candidate also keeps the chunk text, a 180-character snippet, and the document fields the source panel needs, so a row can be opened after a refresh. The extra fields are there so the panel does not need a second fetch.

The client remembers developer mode and the retrieval settings (`mode`, `rerank`, `k`) in localStorage. Those settings are sent only while developer mode is on. A refreshed refusal uses the stored candidates for "Closest passages found", the top three in the default rank order.

**Cost.** The debug object duplicates chunk text that Postgres already stores. Turning developer mode off does not stop the server from writing the column; it only stops the ask response from including it. A vector or BM25 ask has null fused and re-rank ranks, because those stages did not run.

---

## 2026-10-14 — Citation check keeps abbreviations inside the sentence

**Context.** A period followed by a space was always a new sentence. `B.S. in Computer Science [1].` became an uncited fragment `B.S.` plus a cited remainder, and `CITATION_UNCITED_MAX_SHARE=0` then withdrew the whole draft after it had already streamed.

**Decision.** `_split_sentences` leaves a period in place when the next word starts with a lowercase letter, when the token is a one-letter initial or a dotted initialism (`B.S.`, `U.S.`, `e.g.`), when it is in a short abbreviation list (`Ph.D.`, `Jan.`, `Inc.`, `Dr.`), or when digits sit on both sides. `!` and `?` still split. The product defaults stay `CITATION_POLICY=refuse` and `CITATION_UNCITED_MAX_SHARE=0`. A local `.env` can set `strip` and `0.5` so a partly cited answer is kept or trimmed instead of replaced by the refusal card.

The same local file sets `REFUSAL_MIN_SCORE=0.05`. `cross-encoder/ms-marco-MiniLM-L-6-v2` scored a resume passage that contains the employer at 0.12 for the question as asked, and about 0.99 only after a rewrite inserted the person's name from an earlier answer. The product default stays 0.15. The cutoff applies only to the top score: passages below the top k never reach the model either way. 0.05 lets that 0.12 passage through and still refuses when the best score is near 0.

---

## 2026-10-21 — Phase 2 cleanup: scoring does not import the database

**Context.** Phase 3 eval has to run chunking, BM25, hybrid fusion, re-rank, the refusal gate, citation checks, and prompt rendering with no Postgres and no Clerk. The scoring module was also the place that loaded chunk rows, and the answer helpers were typed as ORM models.

**Decision.** `app.api.retrieval` loads the chunk rows and the BM25 cache. `execute` only scores. `SourceType` lives next to the citation helpers, and the ORM re-exports it so existing imports keep the same enum. A new conversation row is created in the ask route. `rewrite_question` takes any object with `role` and `content`, which a `Message` row still is. Thresholds, prompt files, and ranking are unchanged.

**Cost.** `/search` and `/ask` import the loader from `app.api.retrieval`. Nothing outside the ask route was constructing conversations through `app.rag.answer`.

