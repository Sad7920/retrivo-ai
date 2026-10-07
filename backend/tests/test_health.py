from fastapi.testclient import TestClient


def test_health_is_public_and_reports_version(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0-test"}
