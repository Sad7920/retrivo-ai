# Retrivo AI

Ask your documents. Get answers with exact-paragraph citations — or an honest
refusal when the evidence isn't there.

Retrivo is a grounded question-answering platform. You upload PDFs, Markdown and
web pages into a workspace, ask questions, and every factual sentence in the
answer carries a citation that resolves to the exact paragraph it came from. When
the retrieved evidence doesn't support an answer, the system says so instead of
guessing — that refusal is a first-class success state, not an error.

This is an engineering portfolio project. Correctness, testability and
measurability matter more than feature count.

**Status: milestone M3.1.** Workspaces, Clerk auth, document ingestion, local
semantic search, a cross-encoder re-rank, a cited answer, and the workspace UI.
The eval corpus and golden-dataset tools live in [`eval/`](eval/README.md).
Prompt text lives in `/prompts` as versioned YAML. Each assistant message
records which version produced it, and stores the retrieval trace so it can be
inspected later.
Upload a PDF or Markdown file, or a public URL, from `/app/w/{id}`. Parsing and
embedding run in the background: the document moves to `ready` once its chunks are in Postgres and
Chroma. Asking a question streams the answer over server-sent events; each
`[n]` marker is a citation chip that opens the supporting chunk. A question the
documents do not support is the amber card "I don't have enough evidence in the
provided documents to answer this." Settings in the sidebar turn on developer
mode, which remembers a retrieval mode, re-rank, and depth, and adds Inspect
on each answer.

---

## Architecture

The browser holds a Clerk session and calls FastAPI with that session's JWT.
The API verifies the token against Clerk's JWKS and scopes every query to the
caller's workspaces. Postgres stores users, workspaces, documents, chunks, and
conversations. Chroma stores one cosine collection per workspace. BM25 is an
in-process index, rebuilt after a document is indexed or deleted. Prompt text
is loaded from `/prompts`. Gemini is called only through `LLMClient`. The eval
tools reuse the chunker and that client from the golden-set workflow.

```mermaid
flowchart TB
  User([User]) --> Web["Next.js App Router"]
  Clerk["Clerk"] --> Web
  Web -->|"Bearer JWT"| API["FastAPI"]
  API --> Auth["Verify JWT via JWKS"]
  Auth --> Routes["Workspaces, documents, conversations, search, ask"]

  Routes --> Ingest["Ingestion"]
  Routes --> Ask["Ask"]

  Ingest --> PG[("Postgres")]
  Ingest --> Chroma[("Chroma")]
  Ask --> PG
  Ask --> Chroma
  Ask --> BM25["BM25 index"]
  Prompts["/prompts YAML"] --> Ask
  Ask --> Gemini["Gemini"]

  Eval["eval tools"] -.-> Ingest
  Eval -.-> Gemini
```

A PDF, Markdown file, or public URL is parsed into blocks, chunked, and
embedded with `BAAI/bge-small-en-v1.5`. Chunks are written to Postgres and
Chroma after the upload response, and the document moves to `ready` when that
finishes. A question is rewritten when it follows an earlier turn, retrieved
as vector plus BM25, fused with reciprocal rank fusion, and re-ranked by a
cross-encoder. A weak top score returns the refusal before Gemini is called.
Otherwise the model writes a cited answer, and a factual sentence without a
`[n]` marker becomes a refusal.

```mermaid
flowchart LR
  Q["Question"] --> Rewrite["Rewrite follow-up"]
  Rewrite --> Retrieve["Vector and BM25"]
  Retrieve --> Fuse["Reciprocal rank fusion"]
  Fuse --> Rerank["Cross-encoder"]
  Rerank --> Gate{"Score above threshold?"}
  Gate -->|no| Refuse["Refusal"]
  Gate -->|yes| LLM["Gemini"]
  LLM --> Cite["Citation check"]
  Cite -->|pass| Answer["Cited answer"]
  Cite -->|fail| Refuse
```

## RAG pipeline

Indexing and asking are separate paths that meet in Postgres and Chroma.
Passages are embedded as stored. A query is embedded with the BGE instruction
prefix. Hybrid retrieval fuses the two ranked lists, re-ranks them, and the
answer is written only from the chunks that remain.

```mermaid
flowchart TB
  subgraph index [Index]
    Doc["PDF, Markdown, or URL"] --> Parse["Parse into blocks"]
    Parse --> Chunk["Chunk blocks"]
    Chunk --> EmbedDoc["Embed passages"]
    EmbedDoc --> PG[("Postgres")]
    EmbedDoc --> Chroma[("Chroma")]
    EmbedDoc --> Invalidate["Invalidate BM25 cache"]
  end

  subgraph query [Query]
    Question["Question and recent turns"] --> Rewrite["Standalone query"]
    Rewrite --> EmbedQ["Embed query with BGE prefix"]
    EmbedQ --> Vector["Vector search"]
    Rewrite --> BM25["BM25 search"]
    Vector --> Fuse["Reciprocal rank fusion"]
    BM25 --> Fuse
    Fuse --> Rerank["Cross-encoder re-rank"]
    Rerank --> Hydrate["Attach chunk text"]
    Hydrate --> Gate{"Top score passes the gate?"}
    Gate -->|refuse| Refuse["Refusal and closest passages"]
    Gate -->|continue| Prompt["Render answer prompt"]
    Prompt --> Model["Gemini"]
    Model --> Review["Clean markers and check citations"]
    Review -->|refuse| Refuse
    Review -->|keep| Ground{"Grounding check enabled?"}
    Ground -->|off| Cited["Cited answer"]
    Ground -->|on| Second["Grounding call on cited chunks"]
    Second -->|supported| Cited
    Second -->|rejected| Refuse
  end

  Chroma --> Vector
  PG --> BM25
  PG --> Hydrate
```

## Layout

```
backend/    FastAPI, SQLAlchemy 2.0, Alembic — the API
frontend/   Next.js App Router, TypeScript, Tailwind v4, shadcn/ui
eval/       Golden dataset, pinned docs corpus, and review tools (M3.1)
prompts/    Versioned YAML prompts (M2.4)
docs/       Design system and the decision log
```

## Prerequisites

| Tool | Version | Notes |
| --- | --- | --- |
| Python | 3.11+ | |
| [uv](https://docs.astral.sh/uv/) | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Node | 20+ | Developed on 24 |
| Neon Postgres | — | Any Postgres works; Neon is what the project targets |
| Clerk | — | A development instance is free |

No Docker. Everything runs with the commands below.

---

## Setup

### 1. Clerk

Create an application in the [Clerk dashboard](https://dashboard.clerk.com). From
**API keys** you need:

- the **publishable key** (`pk_test_…`) and **secret key** (`sk_test_…`) for the frontend
- your **Frontend API URL** (looks like `https://verb-noun-00.clerk.accounts.dev`) for the backend

### 2. Backend

```bash
cd backend
cp .env.example .env     # then fill in DATABASE_URL, CLERK_JWKS_URL, CLERK_ISSUER
uv sync
uv run alembic upgrade head
```

`DATABASE_URL` is the Neon connection string with the psycopg driver prefix:

```
postgresql+psycopg://USER:PASSWORD@HOST.neon.tech/neondb?sslmode=require
```

`CLERK_JWKS_URL` is your Frontend API URL with `/.well-known/jwks.json` appended.
`CLERK_ISSUER` is the same URL with no trailing slash.

The first time a document is indexed, the backend downloads
`BAAI/bge-small-en-v1.5` from Hugging Face (about 130 MB of weights, plus the
tokenizer). The files land in the Hugging Face cache, `~/.cache/huggingface`
by default, and are not downloaded again. Set `HF_HOME` to put that cache
somewhere else. Chunking uses the same model's tokenizer, which arrives with
the download. After the files are cached, ingestion and `/search` run locally
and do not call an embeddings API. The same download happens the first time
you run `uv run pytest`, because the indexing test loads the real model.

The first question that re-ranks, which is the default, also downloads the
cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2` into that cache. `pytest`
turns re-ranking off, so the suite does not download it. A normal `/ask` and
`uv run python scripts/bench_retrieval.py` do. Set `RERANK_MODEL` to
`BAAI/bge-reranker-base` if you want that scorer instead; it is a separate
download.

### 3. Frontend

```bash
cd frontend
cp .env.example .env.local   # then fill in the two Clerk keys
npm install
```

---

## Running

Two terminals.

```bash
# Terminal 1 — API on http://localhost:8000
cd backend
uv run uvicorn app.main:app --reload
```

```bash
# Terminal 2 — web on http://localhost:3000
cd frontend
npm run dev
```

| URL | What |
| --- | --- |
| http://localhost:3000 | Landing page |
| http://localhost:3000/app | Workspaces (requires sign-in) |
| http://localhost:3000/dev/design | Design system reference (dev only) |
| http://localhost:8000/docs | OpenAPI explorer |
| http://localhost:8000/health | Liveness check |

---

## Checks

```bash
# Backend
cd backend
uv run alembic upgrade head   # includes the message prompt ref, hash, and debug payload
uv run pytest          # 193 tests; the live Gemini test is skipped
# uv run pytest -m "not slow"  # skips the tests that load the real embedding model
# uv run pytest --live # optional: one real Gemini call, needs GEMINI_API_KEY
uv run ruff check .
uv run ruff format --check .

# Eval corpus and golden dataset (no network once the corpus is committed)
uv run python ../eval/tools/fetch_corpus.py --check
uv run python ../eval/tools/validate_dataset.py
uv run pytest ../eval/tests

# Frontend
cd frontend
npm run lint
npm run build          # includes the TypeScript check
npm test               # Vitest: citations, chips, refusal card, debug table, stream reducer
npm run test:e2e       # Playwright smoke: landing page and the sign-in redirect
```

The Playwright run needs a Chromium binary the first time:
`npx playwright install chromium`. It does not sign in. The workspace itself
is exercised by hand: upload a PDF, a Markdown file, and a URL, wait until
each badge says Ready, ask a question, and open a citation. Turn on developer
mode in Settings, ask again, and open Inspect: the timings bar and the
candidate table should still be there after a refresh. A question the
documents cannot answer shows the amber card, including when a later check
replaces text that already streamed. Refreshing the page keeps the
conversation, because it is stored on the API and selected with `?c=`.

---

## API

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `/health` | public | `{status, version}` |
| GET | `/me` | required | The authenticated user |
| GET | `/workspaces` | required | Only your own |
| POST | `/workspaces` | required | 409 if the name is already yours |
| PATCH | `/workspaces/{id}` | required | 404 if not yours |
| DELETE | `/workspaces/{id}` | required | Removes the Chroma collection. 404 if not yours |
| POST | `/workspaces/{id}/documents` | required | Multipart file (`.pdf`, `.md`, `.markdown`). 409 on duplicate content |
| POST | `/workspaces/{id}/documents/url` | required | `{url}`. Private/loopback/link-local hosts are 400 |
| GET | `/workspaces/{id}/documents` | required | Documents in that workspace |
| GET | `/documents/{id}` | required | Includes `block_count` and `chunk_count`. 404 if not yours |
| GET | `/documents/{id}/blocks` | required | Parsed blocks; `limit` and `offset` |
| DELETE | `/documents/{id}` | required | Also deletes the document's vectors. 404 if not yours |
| GET | `/workspaces/{id}/search` | required | Debug search. `q` is required, `k` defaults to 5 (max 20), `mode` is `vector`, `bm25`, or `hybrid` (default). `rerank` is optional |
| POST | `/workspaces/{id}/ask` | required | `{question, conversation_id?, k?, mode?, rerank?}`. `mode` is `vector`, `bm25`, or `hybrid` (default). JSON, or SSE with `?stream=true` or `Accept: text/event-stream`. `?debug=true` adds the retrieval trace to the response |
| GET | `/workspaces/{id}/conversations` | required | Newest first. 404 if the workspace is not yours |
| GET | `/conversations/{id}/messages` | required | Oldest first. 404 if the conversation is not yours |
| DELETE | `/conversations/{id}` | required | 404 if it is not yours |

File uploads are stored under `backend/data/uploads/{workspace_id}/`. Parsing
and indexing run after the response: the create call returns `status: pending`,
then a GET shows `ready` or `failed`. Chunks are stored in Postgres and in
Chroma at `backend/data/chroma` (one cosine collection per workspace). Deleting
a document removes its vectors; deleting a workspace removes the collection.
A scanned PDF fails with `"scanned PDFs are not supported yet"`.

Defaults, all overridable in `backend/.env`: uploads and fetched pages are
capped at 20 MiB (`MAX_UPLOAD_BYTES`, `FETCH_MAX_BYTES`). A URL fetch times out
after 15 seconds (`FETCH_TIMEOUT_SECONDS`), follows at most 5 redirects
(`FETCH_MAX_REDIRECTS`), and sends `RetrivoAI/0.1 (document-ingestion)` as
`FETCH_USER_AGENT`. Chunks target 600 BGE tokens, never exceed 800, and overlap
by 100 (`CHUNK_TARGET_TOKENS`, `CHUNK_MAX_TOKENS`, `CHUNK_OVERLAP_TOKENS`).
Blocks under 50 tokens are merged with a neighbour in the same section
(`CHUNK_MIN_TOKENS`). Embeddings use `BAAI/bge-small-en-v1.5`
(`EMBEDDING_MODEL`); only queries receive the BGE instruction prefix.

Answers use Gemini. Set `GEMINI_API_KEY` and, if you want a different model,
`GEMINI_MODEL` (default `gemini-3.8-flash`). A request times out after
`GEMINI_TIMEOUT_SECONDS` (default 30). A 429 or 5xx is retried
`GEMINI_MAX_RETRIES` times (default 3) with exponential backoff and jitter
(`GEMINI_RETRY_BASE_SECONDS`, default 0.5). The Gemini free tier returns 429
often; once those retries are spent the API answers with a fixed sentence and
does not pass through the provider's error body. The retrieval
depth is `FINAL_K` (default 5); a request can pass `k`, up to 20.
`mode` on `/search` and `/ask` is `vector`, `bm25`, or `hybrid` (the default).
Hybrid takes the top `RETRIEVAL_N1` vector hits and the top `RETRIEVAL_N2` BM25
hits (both default 20), fuses them with Reciprocal Rank Fusion at
`RETRIEVAL_RRF_K` (default 60). When `RERANK_ENABLED` is true (the default),
that fused list is the top `RERANK_CANDIDATES` (default 24) and a cross-encoder
(`RERANK_MODEL`, default `cross-encoder/ms-marco-MiniLM-L-6-v2`) re-ranks it
down to `k`. Set `RERANK_MODEL` to `BAAI/bge-reranker-base` to swap the scorer.
`"rerank": false` on the request skips the stage. If the model fails to load,
the answer still returns and the order stays the fused order. With re-ranking
off, the fused list is capped by `RETRIEVAL_FINAL_K` (default 20). The BM25
index is cached per workspace and rebuilt on the next query after a document is
indexed or deleted. `score` is the re-rank score when that stage ran, otherwise
the score for the selected mode. Vector, BM25, fused, and re-rank scores are
extra optional fields on a hit. The `done` event and the assistant message
include `retrieval_trace` (`embed_ms`, `vector_ms`, `bm25_ms`, `fusion_ms`,
`rerank_ms`, `llm_ms`).

Per-stage latency for a small local corpus:

```bash
cd backend
uv run python scripts/bench_retrieval.py -n 20
```

The first run downloads the embedding model and the cross-encoder
(`RERANK_MODEL`). `-n` is how many queries to time (default 20). Those queries
start after a warm-up, so the printed p50 and p95 per stage do not include the
model load. `llm_ms` is 0 here; that timer is the answer call on `/ask`.

Follow-up questions are rewritten into a standalone query using the last
`CONVERSATION_HISTORY_MESSAGES` (default 6) before retrieval. The answer itself
is generated only from the retrieved chunks. Each citation includes the chunk
text and its page or heading. A `[n]` marker that was not in the retrieved set
is removed before the answer is stored or streamed.

A question is refused before the answer model is called when retrieval returns
nothing, or when the top re-rank score (a sigmoid from 0 to 1) is below
`REFUSAL_MIN_SCORE` (default 0.15). Vector-only, BM25-only, and `"rerank": false`
have no sigmoid, so only an empty result list refuses at that gate. The model
is told to reply with the sentinel `INSUFFICIENT_EVIDENCE` when the sources do
not support an answer; that is stored as a refusal with reason `model_declined`.
After generation, every factual sentence must contain a `[n]` for a retrieved
chunk. Markdown headings, a short list of transition lines, and fenced code are
ignored. If the share of uncited factual sentences is above
`CITATION_UNCITED_MAX_SHARE` (default 0, so any uncited factual sentence fails),
`CITATION_POLICY` is `refuse` (the default) or `strip`. `GROUNDING_CHECK_ENABLED`
(default false) adds a second model call that must return
`{"supported": true, "unsupported_claims": []}`. A parse failure or a failed
call keeps the cited answer and is logged.

The JSON body, the `done` event, and the assistant message include `status`
(`answered` or `refused`) and `refusal_reason` (`no_relevant_evidence`,
`model_declined`, `citation_violation`, `ungrounded_claims`, or null). A
refusal's `answer` is always "I don't have enough evidence in the provided
documents to answer this." `closest_sources` lists up to three retrieved chunks,
each labeled "related but insufficient".

The JSON body and the `done` event also include `prompt_version` (`v1`). The
assistant message stores `prompt_ref` (`answer@v1`) and `prompt_hash` (sha256 of
that prompt file). User messages leave both null.

Every assistant message also stores `debug`: the retrieval mode, stage timings
in milliseconds, one row per candidate (vector, BM25, fused, and re-rank rank
and score, plus `used_in_context`), `prompt_ref`, model, token usage, status,
refusal reason, and the thresholds that applied (`refusal_min_score`,
`citation_uncited_max_share`, `k`, and whether re-rank ran). `?debug=true` on
`/ask` puts that object on the JSON body and on the `done` event. Without the
flag those fields are null. `GET /conversations/{id}/messages` always returns
the stored copy. User messages leave `debug` null. A workspace you do not own
is still 404, including when `debug=true`.

### Prompt versions

Prompt text lives in `/prompts`, one version per file. The loader finds that
directory from `backend/app/prompts/loader.py`, so the CLI works from any
working directory once `app` can be imported. A file looks like this:

| Field | Role |
| --- | --- |
| `id`, `version` | Must match the filename `<id>.<version>.yaml` (`answer.v1.yaml`) |
| `description` | One line, shown by `list` |
| `changelog` | `version`, `date`, and `note`. Include the file's own version |
| `model_params` | `temperature` and `max_output_tokens`, passed on to the model call |
| `variables` | Every Jinja name the templates use. Each declared name has to appear in a template |
| `templates` | `system` and `user`, Jinja2. Question and chunk text are variables |

`prompts/manifest.yaml` maps each id to the active version (`answer: v1`).
To add a version, copy the file (`answer.v3.yaml`), set `version`, and add a
changelog entry. Leave the previous file as it is: its bytes are the stored
hash. Switch the active version in the manifest, or for one process:

```bash
PROMPT_OVERRIDES=answer=v2
```

Several overrides are comma-separated (`answer=v2,query_rewrite=v1`). An unknown
id or version stops startup. `answer.v2.yaml` is shipped and inactive so two
versions can be compared.

```bash
cd backend
uv run python -m app.prompts list
uv run python -m app.prompts show answer
uv run python -m app.prompts diff answer v1 v2
```

Run these from `backend`. They print the prompt files.

Suggest a threshold from a JSONL file of `{"question": "...", "answerable": true}`:

```bash
cd backend
uv run python scripts/calibrate_threshold.py questions.jsonl --corpus handbook.md
```

The first run downloads the embedding model and the cross-encoder. The script
prints score distributions for answerable and unanswerable questions and a
suggested `REFUSAL_MIN_SCORE`.

JSON ask:

```bash
curl -sS -X POST "http://localhost:8000/workspaces/WORKSPACE_ID/ask" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the solar rebate?"}'
```

Streaming ask (`curl -N` prints each event as it arrives):

```bash
curl -N -X POST "http://localhost:8000/workspaces/WORKSPACE_ID/ask?stream=true&debug=true" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the solar rebate?"}'
```

Events are `retrieval`, `token`, `retract`, `citations`, `done`, and `error`.
`retract` is sent after the tokens when a check that runs after generation
replaces what was streamed. The client discards the tokens and shows
`retract.text` instead. That happens for the sentinel, a citation refusal, an
ungrounded refusal, and when `strip` drops uncited sentences. A retrieval-gate
refusal does not emit `retract`: the refusal message is the only token, because
the model was not called. A rate limit that survives the retries is HTTP 429
with `{"detail":"The model is rate limited, try again shortly."}`, or an
`error` event with that sentence if the stream has already started. It is not
a stack trace.

To try URL ingest against a real docs page (needs a Clerk session token):

```bash
curl -sS -X POST "http://localhost:8000/workspaces/WORKSPACE_ID/documents/url" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://react.dev/learn"}'
```

Authentication is a Clerk session token in `Authorization: Bearer <token>`. The
backend verifies the RS256 signature against the instance's JWKS, checks the
issuer, expiry and the `azp` claim, then upserts the user by `clerk_user_id`.

Workspaces belonging to another user return **404**, not 403 — a workspace you
don't own is indistinguishable from one that doesn't exist.

---

## Design system

[`docs/design/DESIGN.md`](docs/design/DESIGN.md) is the written reference;
`frontend/app/globals.css` is the implementation; `/dev/design` is the visual test.
If any of the three disagree with `.cursor/rules/retrivo.mdc`, the rules file wins.

Components never contain a hex value. Everything resolves through a token.

Decisions that were ambiguous at the time are recorded in
[`docs/decisions.md`](docs/decisions.md).
