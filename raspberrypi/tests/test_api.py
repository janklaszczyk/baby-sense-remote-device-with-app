from fastapi.testclient import TestClient

from babysense.api.app import app


def test_health_endpoint_without_database(monkeypatch):
    monkeypatch.setenv("BABY_SENSE_DATABASE_URL", "")
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
