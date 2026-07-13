import uuid
from datetime import UTC, datetime

from agent_api.db import get_session
from agent_api.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "agent-api"}


def test_jira_link_page_has_secret_safe_headers() -> None:
    response = client.get("/jira/link")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert 'type="password"' in response.text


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


def test_message_returns_approval_card(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from agent_api.orchestrator import ApprovalPending

    async def fake_session():  # type: ignore[no-untyped-def]
        yield object()

    async def fake_ensure(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    async def fake_run(self, **_kwargs):  # type: ignore[no-untyped-def]
        raise ApprovalPending(
            uuid.UUID("00000000-0000-0000-0000-000000000002"),
            "Create Bug in DEMO: Login failure",
            datetime(2026, 7, 5, 12, 10, tzinfo=UTC),
        )

    app.dependency_overrides[get_session] = fake_session
    monkeypatch.setattr("agent_api.main.ensure_user_and_session", fake_ensure)
    monkeypatch.setattr("agent_api.main.OpenClawRuntime.run", fake_run)
    response = client.post(
        "/api/messages",
        headers={"authorization": "Bearer change-me"},
        json={
            "message": {"text": "Create a bug"},
            "actor": {"aad_object_id": "aad-1", "email": "a@example.com", "display_name": "A"},
            "teams": {"tenant_id": "t", "conversation_id": "c", "scope": "personal"},
        },
    )
    assert response.status_code == 200
    assert response.json()["approval_card"] == {
        "approval_id": "00000000-0000-0000-0000-000000000002",
        "summary": "Create Bug in DEMO: Login failure",
        "expires_at": "2026-07-05T12:10:00Z",
        "risk_level": "medium",
    }
    app.dependency_overrides.clear()
