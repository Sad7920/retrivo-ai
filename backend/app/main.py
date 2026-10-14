from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import ask, conversations, documents, health, me, search, workspaces
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.llm.types import LLMError, LLMRateLimitError, LLMUnavailableError
from app.prompts import boot_prompts

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(
    title="Retrivo AI API",
    version=settings.app_version,
    description="Grounded document QA with exact-paragraph citations.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(me.router)
app.include_router(workspaces.router)
app.include_router(search.router)
app.include_router(documents.workspace_router)
app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(conversations.workspace_router)
app.include_router(conversations.router)

# A missing or malformed active prompt stops import, before the process serves.
boot_prompts()


@app.exception_handler(LLMRateLimitError)
async def llm_rate_limited(_request: Request, exc: LLMRateLimitError) -> JSONResponse:
    return JSONResponse(status_code=429, content={"detail": str(exc)})


@app.exception_handler(LLMUnavailableError)
async def llm_unavailable(_request: Request, exc: LLMUnavailableError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(LLMError)
async def llm_failed(_request: Request, exc: LLMError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})
