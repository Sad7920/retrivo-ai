"""Unauthenticated access is rejected before any handler runs."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError

from app.api import deps
from app.core.config import get_settings


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/me"),
        ("get", "/workspaces"),
        ("post", "/workspaces"),
        ("patch", "/workspaces/00000000-0000-0000-0000-000000000000"),
        ("delete", "/workspaces/00000000-0000-0000-0000-000000000000"),
        ("get", "/workspaces/00000000-0000-0000-0000-000000000000/documents"),
        ("post", "/workspaces/00000000-0000-0000-0000-000000000000/documents"),
        ("post", "/workspaces/00000000-0000-0000-0000-000000000000/documents/url"),
        ("get", "/documents/00000000-0000-0000-0000-000000000000"),
        ("get", "/documents/00000000-0000-0000-0000-000000000000/blocks"),
        ("delete", "/documents/00000000-0000-0000-0000-000000000000"),
        ("get", "/workspaces/00000000-0000-0000-0000-000000000000/search?q=hello"),
        ("post", "/workspaces/00000000-0000-0000-0000-000000000000/ask"),
        ("get", "/workspaces/00000000-0000-0000-0000-000000000000/conversations"),
        ("get", "/conversations/00000000-0000-0000-0000-000000000000/messages"),
        ("delete", "/conversations/00000000-0000-0000-0000-000000000000"),
    ],
)
def test_protected_routes_require_a_token(client: TestClient, method: str, path: str) -> None:
    response = client.request(method, path, json={"name": "whatever"})

    assert response.status_code == 401


def test_malformed_authorization_header_is_rejected(client: TestClient) -> None:
    response = client.get("/workspaces", headers={"Authorization": "Basic abc123"})

    assert response.status_code == 401


def test_garbage_bearer_token_is_rejected(client: TestClient) -> None:
    response = client.get("/workspaces", headers={"Authorization": "Bearer not-a-jwt"})

    assert response.status_code == 401


def test_unreachable_jwks_is_503_not_401(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A token we cannot check is not the same as a token we checked and rejected.

    Reporting 401 here blames the caller for our own outage and hides the real
    fault, which is exactly how a misconfigured JWKS URL stays hidden.
    """

    class Unreachable:
        def get_signing_key_from_jwt(self, token: str) -> None:
            raise PyJWKClientConnectionError("cannot reach the JWKS endpoint")

    monkeypatch.setattr(deps, "_get_jwks_client", lambda settings: Unreachable())

    response = client.get("/workspaces", headers={"Authorization": "Bearer any.old.token"})

    assert response.status_code == 503


def test_azp_outside_the_allowed_origins_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Key:
        key = "not-used"

    class _Client:
        def get_signing_key_from_jwt(self, token: str) -> _Key:
            return _Key()

    monkeypatch.setattr(deps, "_get_jwks_client", lambda settings: _Client())
    monkeypatch.setattr(
        deps.jwt,
        "decode",
        lambda *args, **kwargs: {"sub": "user_test", "azp": "https://evil.example"},
    )

    with pytest.raises(HTTPException) as caught:
        deps.verify_clerk_token("header.payload.sig", get_settings())

    assert caught.value.status_code == 401
