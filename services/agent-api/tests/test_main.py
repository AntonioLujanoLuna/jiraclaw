import uuid

from agent_api.db import get_session
from agent_api.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "agent-api"}


def test_message_contract(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async def fake_session():  # type: ignore[no-untyped-def]
        yield object()

    async def fake_ensure(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    async def fake_run(self, **_kwargs):  # type: ignore[no-untyped-def]
        return "Found DEMO-1"

    app.dependency_overrides[get_session] = fake_session
    monkeypatch.setattr("agent_api.main.ensure_user_and_session", fake_ensure)
    monkeypatch.setattr("agent_api.main.OpenClawRuntime.run", fake_run)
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
    assert response.json()["text"] == "Found DEMO-1"
    app.dependency_overrides.clear()


def test_message_requires_service_authentication() -> None:
    response = client.post("/api/messages", json={})
    assert response.status_code == 401
