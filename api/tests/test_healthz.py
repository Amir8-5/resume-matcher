from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_healthz_ok() -> None:
    response = client.get("/api/v1/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
