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
