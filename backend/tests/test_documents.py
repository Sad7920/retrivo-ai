"""Document API: upload, URL ingest, ownership, duplicates, failed parse."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import FIXTURES_DIR, AsUser
from tests.pdf_factory import make_empty_pdf, make_pdf


def _workspace(as_user: AsUser, name: str = "Research") -> tuple[TestClient, str]:
    client = as_user("a")
    workspace_id = client.post("/workspaces", json={"name": name}).json()["id"]
    return client, workspace_id


def test_upload_pdf_sets_one_based_page_numbers(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    data = make_pdf(["Page one paragraph.\n\nStill page one.", "Page two paragraph."])

    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("report.pdf", data, "application/pdf")},
    )
    assert created.status_code == 201
    assert created.json()["status"] == "pending"

    document_id = created.json()["id"]
    fetched = client.get(f"/documents/{document_id}")
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["status"] == "ready"
    assert body["page_count"] == 2
    assert body["block_count"] == 3
    assert body["chunk_count"] > 0
    listed = client.get(f"/workspaces/{workspace_id}/documents").json()
    assert listed[0]["block_count"] == body["block_count"]
    assert listed[0]["chunk_count"] == body["chunk_count"]

    blocks = client.get(f"/documents/{document_id}/blocks").json()["items"]
    assert [block["page"] for block in blocks] == [1, 1, 2]
    assert blocks[0]["text"] == "Page one paragraph."


def test_upload_markdown_sets_heading_path(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    markdown = Path(FIXTURES_DIR / "nested.md").read_bytes()

    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("nested.md", markdown, "text/markdown")},
    )
    assert created.status_code == 201
    document_id = created.json()["id"]

    fetched = client.get(f"/documents/{document_id}")
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["chunk_count"] > 0

    blocks = client.get(f"/documents/{document_id}/blocks").json()["items"]
    heading_paths = [tuple(block["heading_path"]) for block in blocks]
    assert ("Routing", "Dynamic Routes") in heading_paths
    assert ("Routing", "Linking") in heading_paths


def test_url_ingest_uses_html_heading_path(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    html = Path(FIXTURES_DIR / "article.html").read_text(encoding="utf-8")
    monkeypatch.setattr("app.api.routes.documents.validate_url", lambda url: None)
    monkeypatch.setattr("app.ingestion.web.fetch_url", lambda url: html)

    client, workspace_id = _workspace(as_user)
    created = client.post(
        f"/workspaces/{workspace_id}/documents/url",
        json={"url": "https://react.dev/learn/routing"},
    )
    assert created.status_code == 201
    document_id = created.json()["id"]

    fetched = client.get(f"/documents/{document_id}")
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["source_type"] == "web"
    assert fetched.json()["chunk_count"] > 0

    blocks = client.get(f"/documents/{document_id}/blocks").json()["items"]
    assert ["Routing", "Dynamic Routes"] in [block["heading_path"] for block in blocks]


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/docs",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.8/internal",
    ],
)
def test_private_ip_urls_are_rejected(as_user: AsUser, url: str) -> None:
    client, workspace_id = _workspace(as_user)
    response = client.post(f"/workspaces/{workspace_id}/documents/url", json={"url": url})
    assert response.status_code == 400
    assert client.get(f"/workspaces/{workspace_id}/documents").json() == []


def test_duplicate_upload_returns_409_with_existing_document(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    data = make_pdf(["Same bytes twice."])
    files = {"file": ("report.pdf", data, "application/pdf")}

    first = client.post(f"/workspaces/{workspace_id}/documents", files=files)
    assert first.status_code == 201

    duplicate = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("report.pdf", data, "application/pdf")},
    )
    assert duplicate.status_code == 409
    detail = duplicate.json()["detail"]
    assert "already exists" in detail["message"]
    assert detail["document"]["id"] == first.json()["id"]


def test_scanned_pdf_sets_failed_status(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("scan.pdf", make_empty_pdf(), "application/pdf")},
    )
    assert created.status_code == 201
    document_id = created.json()["id"]

    fetched = client.get(f"/documents/{document_id}")
    assert fetched.json()["status"] == "failed"
    assert fetched.json()["chunk_count"] == 0
    assert "scanned PDFs are not supported yet" in fetched.json()["error"]


def test_reject_unsupported_extension_and_empty_file(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    assert (
        client.post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        ).status_code
        == 422
    )


def test_list_blocks_paginates(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    data = make_pdf(["One.\n\nTwo.\n\nThree."])
    document_id = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("pages.pdf", data, "application/pdf")},
    ).json()["id"]

    page = client.get(f"/documents/{document_id}/blocks", params={"limit": 2, "offset": 1})
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 3
    assert body["limit"] == 2
    assert body["offset"] == 1
    assert len(body["items"]) == 2
    assert body["items"][0]["text"] == "Two."


def test_delete_document(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user)
    document_id = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("gone.pdf", make_pdf(["bye"]), "application/pdf")},
    ).json()["id"]

    assert client.delete(f"/documents/{document_id}").status_code == 204
    assert client.get(f"/documents/{document_id}").status_code == 404
    assert client.get(f"/workspaces/{workspace_id}/documents").json() == []


class TestDocumentOwnership:
    def test_b_does_not_see_a_documents(self, as_user: AsUser) -> None:
        client_a, workspace_id = _workspace(as_user)
        client_a.post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("secret.pdf", make_pdf(["hidden"]), "application/pdf")},
        )
        client_b = as_user("b")
        assert client_b.get(f"/workspaces/{workspace_id}/documents").status_code == 404

    def test_b_cannot_read_or_delete_a_document(self, as_user: AsUser) -> None:
        client_a, workspace_id = _workspace(as_user)
        document_id = client_a.post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("secret.pdf", make_pdf(["hidden"]), "application/pdf")},
        ).json()["id"]

        client_b = as_user("b")
        assert client_b.get(f"/documents/{document_id}").status_code == 404
        assert client_b.get(f"/documents/{document_id}/blocks").status_code == 404
        assert client_b.delete(f"/documents/{document_id}").status_code == 404
        # as_user("b") overwrites the auth override; re-bind as A before asserting.
        assert as_user("a").get(f"/documents/{document_id}").status_code == 200

    def test_b_cannot_upload_into_a_workspace(self, as_user: AsUser) -> None:
        _, workspace_id = _workspace(as_user)
        response = as_user("b").post(
            f"/workspaces/{workspace_id}/documents",
            files={"file": ("stolen.pdf", make_pdf(["nope"]), "application/pdf")},
        )
        assert response.status_code == 404

    def test_b_cannot_ingest_a_url_into_a_workspace(
        self, as_user: AsUser, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr("app.api.routes.documents.validate_url", lambda url: None)
        _, workspace_id = _workspace(as_user)
        response = as_user("b").post(
            f"/workspaces/{workspace_id}/documents/url",
            json={"url": "https://example.com/docs"},
        )
        assert response.status_code == 404


def test_duplicate_url_returns_409(as_user: AsUser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.api.routes.documents.validate_url", lambda url: None)
    monkeypatch.setattr("app.ingestion.web.fetch_url", lambda url: "<p>Hello</p>")
    client, workspace_id = _workspace(as_user)
    payload = {"url": "https://example.com/docs"}
    first = client.post(f"/workspaces/{workspace_id}/documents/url", json=payload)
    second = client.post(f"/workspaces/{workspace_id}/documents/url", json=payload)
    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()["detail"]["document"]["id"] == first.json()["id"]


def test_oversized_upload_is_413(as_user: AsUser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 8)
    client, workspace_id = _workspace(as_user)
    response = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("note.pdf", b"0123456789", "application/pdf")},
    )
    assert response.status_code == 413
    assert client.get(f"/workspaces/{workspace_id}/documents").json() == []


def test_parent_segments_in_a_filename_stay_inside_the_workspace(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    client, workspace_id = _workspace(as_user)
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("../../secret.pdf", make_pdf(["kept"]), "application/pdf")},
    )
    assert created.status_code == 201
    stored = list(tmp_path.rglob("*.pdf"))
    assert stored
    assert all(path.resolve().is_relative_to(tmp_path.resolve()) for path in stored)
    assert created.json()["name"] == "secret.pdf"


def test_unexpected_parse_error_is_stored_without_the_exception(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("secret /tmp/hidden.pdf")

    monkeypatch.setattr("app.ingestion.pipeline.parse_source", explode)
    client, workspace_id = _workspace(as_user)
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("note.md", b"# Title\n\nBody\n", "text/markdown")},
    )
    assert created.status_code == 201
    fetched = client.get(f"/documents/{created.json()['id']}")
    assert fetched.json()["status"] == "failed"
    assert fetched.json()["error"] == "Parsing failed."
    assert "secret" not in fetched.json()["error"]
