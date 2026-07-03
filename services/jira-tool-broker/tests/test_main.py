from fastapi.testclient import TestClient
from jira_tool_broker.main import app


def test_health() -> None:
    response = TestClient(app).get("/health")
    assert response.json() == {"status": "ok", "service": "jira-tool-broker"}
