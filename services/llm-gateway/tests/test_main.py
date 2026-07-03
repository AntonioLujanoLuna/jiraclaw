from fastapi.testclient import TestClient
from llm_gateway.main import app


def test_health() -> None:
    response = TestClient(app).get("/health")
    assert response.json() == {"status": "ok", "service": "llm-gateway"}
