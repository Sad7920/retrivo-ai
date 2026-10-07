"""Workspace CRUD and ownership isolation."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import USER_A_CLERK_ID

AsUser = Callable[[str], TestClient]


def test_me_returns_the_authenticated_user(as_user: AsUser) -> None:
    response = as_user("a").get("/me")

    assert response.status_code == 200
    assert response.json()["clerk_user_id"] == USER_A_CLERK_ID


def test_create_then_list(as_user: AsUser) -> None:
    client = as_user("a")

    created = client.post("/workspaces", json={"name": "Research"})
    assert created.status_code == 201
    assert created.json()["name"] == "Research"

    listed = client.get("/workspaces")
    assert listed.status_code == 200
    assert [w["name"] for w in listed.json()] == ["Research"]


def test_rename(as_user: AsUser) -> None:
    client = as_user("a")
    workspace_id = client.post("/workspaces", json={"name": "Old"}).json()["id"]

    renamed = client.patch(f"/workspaces/{workspace_id}", json={"name": "New"})

    assert renamed.status_code == 200
    assert renamed.json()["name"] == "New"
    assert client.get("/workspaces").json()[0]["name"] == "New"


def test_delete(as_user: AsUser) -> None:
    client = as_user("a")
    workspace_id = client.post("/workspaces", json={"name": "Temp"}).json()["id"]

    assert client.delete(f"/workspaces/{workspace_id}").status_code == 204
    assert client.get("/workspaces").json() == []
    assert client.delete(f"/workspaces/{workspace_id}").status_code == 404


def test_duplicate_name_for_the_same_user_is_rejected(as_user: AsUser) -> None:
    client = as_user("a")
    client.post("/workspaces", json={"name": "Research"})

    duplicate = client.post("/workspaces", json={"name": "Research"})

    assert duplicate.status_code == 409


def test_same_name_is_allowed_for_different_users(as_user: AsUser) -> None:
    assert as_user("a").post("/workspaces", json={"name": "Research"}).status_code == 201
    assert as_user("b").post("/workspaces", json={"name": "Research"}).status_code == 201


def test_empty_name_is_rejected(as_user: AsUser) -> None:
    assert as_user("a").post("/workspaces", json={"name": ""}).status_code == 422


class TestOwnershipIsolation:
    """Another user's workspace must be indistinguishable from a missing one."""

    def test_b_does_not_see_a_workspaces(self, as_user: AsUser) -> None:
        as_user("a").post("/workspaces", json={"name": "Private"})

        assert as_user("b").get("/workspaces").json() == []

    def test_b_cannot_rename_a_workspace(self, as_user: AsUser) -> None:
        workspace_id = as_user("a").post("/workspaces", json={"name": "Private"}).json()["id"]

        response = as_user("b").patch(f"/workspaces/{workspace_id}", json={"name": "Stolen"})

        assert response.status_code == 404

    def test_b_cannot_delete_a_workspace(self, as_user: AsUser) -> None:
        workspace_id = as_user("a").post("/workspaces", json={"name": "Private"}).json()["id"]

        assert as_user("b").delete(f"/workspaces/{workspace_id}").status_code == 404
        # And it is still there for its owner.
        assert len(as_user("a").get("/workspaces").json()) == 1
