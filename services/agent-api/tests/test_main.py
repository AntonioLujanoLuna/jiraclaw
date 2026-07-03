from agent_api.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "agent-api"}


def test_message_contract() -> None:
    response = client.post(
        "/api/messages",
        headers={"x-request-id": "req-1", "authorization": "Bearer change-me"},
        json={
            "message": {"text": "Show my issues"},
            "actor": {"aad_object_id": "aad-1", "email": "a@example.com", "display_name": "A"},
            "teams": {"tenant_id": "t", "conversation_id": "c", "scope": "personal"},
        },
    )
    assert response.status_code == 200
    assert response.headers["x-request-id"] == "req-1"


def test_message_requires_service_authentication() -> None:
    response = client.post("/api/messages", json={})
    assert response.status_code == 401
