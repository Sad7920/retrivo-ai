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

**Status: milestone M1.1.** Monorepo scaffolding, Clerk authentication, the
Postgres schema, workspace CRUD, and the full design system with a themed app
shell. Ingestion, retrieval and chat arrive in later milestones.

---

## Layout

```
backend/    FastAPI, SQLAlchemy 2.0, Alembic — the API
frontend/   Next.js App Router, TypeScript, Tailwind v4, shadcn/ui
eval/       Golden dataset and eval runners (M3)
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
uv run pytest          # 19 tests: health, CRUD, ownership isolation, 401s
uv run ruff check .
uv run ruff format --check .

# Frontend
cd frontend
npm run lint
npm run build          # includes the TypeScript check
```

---

## API

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| GET | `/health` | public | `{status, version}` |
| GET | `/me` | required | The authenticated user |
| GET | `/workspaces` | required | Only your own |
| POST | `/workspaces` | required | 409 if the name is already yours |
| PATCH | `/workspaces/{id}` | required | 404 if not yours |
| DELETE | `/workspaces/{id}` | required | 404 if not yours |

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
