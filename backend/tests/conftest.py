"""Test fixtures.

The suite runs against a temporary SQLite file so `pytest` needs no network
and no Neon branch. The ORM models are deliberately dialect-neutral, so the same
`Base.metadata` that Alembic emits for Postgres creates the schema here.

A file, rather than `:memory:`, lets the request session and the background
parse task (which runs in a threadpool) open separate connections and still
see the same rows.
"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

# Settings are read at import time, so the environment has to be populated before
# anything under `app` is imported.
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("CLERK_JWKS_URL", "https://example.clerk.accounts.dev/.well-known/jwks.json")
os.environ.setdefault("CLERK_ISSUER", "https://example.clerk.accounts.dev")
os.environ.setdefault("FRONTEND_ORIGIN", "http://localhost:3000")
os.environ.setdefault("APP_VERSION", "0.1.0-test")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
# Production defaults re-ranking on. Force it off here so the suite never
# downloads the cross-encoder. Tests that need it pass a stub.
os.environ["RERANK_ENABLED"] = "false"
# A developer .env may pin a prompt version or loosen the citation check.
# Tests follow the manifest and the product defaults unless they set these.
os.environ["PROMPT_OVERRIDES"] = ""
os.environ["CITATION_POLICY"] = "refuse"
os.environ["CITATION_UNCITED_MAX_SHARE"] = "0"
os.environ["REFUSAL_MIN_SCORE"] = "0.15"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

from app.api.deps import get_current_user  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.models import Base, User  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from tests.fakes import FakeEmbedder, FakeLLMClient  # noqa: E402

USER_A_CLERK_ID = "user_aaaaaaaaaaaaaaaaaaaaaaaa"
USER_B_CLERK_ID = "user_bbbbbbbbbbbbbbbbbbbbbbbb"

FIXTURES_DIR = Path(__file__).parent / "fixtures"

#: Takes "a" or "b" and returns a client authenticated as that user.
AsUser = Callable[[str], TestClient]


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    # SQLite ignores FK constraints unless asked, which would hide cascade bugs.
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="run the test that calls the real Gemini API",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="live Gemini test; run with --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture
def llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLMClient:
    """The model every test talks to. Request it to change the scripted answer."""
    fake = FakeLLMClient()
    monkeypatch.setattr("app.llm.get_llm_client", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def _install_fake_llm(llm: FakeLLMClient) -> FakeLLMClient:
    return llm


@pytest.fixture(autouse=True)
def _upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CHROMA_DIR", str(tmp_path / "chroma"))
    get_settings.cache_clear()
    # Hash vectors, so document tests never download the embedding weights.
    # The semantic-search test patches this back to the real embedder.
    fake = FakeEmbedder()
    monkeypatch.setattr("app.rag.embeddings.get_embedder", lambda: fake)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Session]:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'retrivo.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    previous = db_session.SessionLocal
    db_session.SessionLocal = factory
    session = factory()
    try:
        yield session
    finally:
        session.close()
        db_session.SessionLocal = previous
        Base.metadata.drop_all(engine)
        engine.dispose()


def _override_get_db() -> Iterator[Session]:
    session = db_session.SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def users(db: Session) -> dict[str, User]:
    """Two distinct users, used for the ownership-isolation tests."""
    user_a = User(clerk_user_id=USER_A_CLERK_ID, email="a@example.com")
    user_b = User(clerk_user_id=USER_B_CLERK_ID, email="b@example.com")
    db.add_all([user_a, user_b])
    db.commit()
    db.refresh(user_a)
    db.refresh(user_b)
    return {"a": user_a, "b": user_b}


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """A client with the database overridden but auth left real (so it 401s)."""
    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def as_user(db: Session, users: dict[str, User]) -> Iterator[AsUser]:
    """Factory returning a TestClient authenticated as user 'a' or 'b'."""

    def _as_user(which: str) -> TestClient:
        app.dependency_overrides[get_db] = _override_get_db
        app.dependency_overrides[get_current_user] = lambda: users[which]
        return TestClient(app)

    yield _as_user
    app.dependency_overrides.clear()
