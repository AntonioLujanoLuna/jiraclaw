import json

import httpx
import pytest
from platform_core import JiraDataCenterClient, JiraError, validate_jira_base_url


def test_url_validation_enforces_https_and_allowlist() -> None:
    assert (
        validate_jira_base_url("https://jira.example.test/", ["jira.example.test"])
        == "https://jira.example.test"
    )
    with pytest.raises(ValueError):
        validate_jira_base_url("http://jira.example.test", ["jira.example.test"])
    with pytest.raises(ValueError):
        validate_jira_base_url("https://evil.example.test", ["jira.example.test"])


@pytest.mark.asyncio
async def test_client_sends_pat_and_parses_myself() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer top-secret"
        return httpx.Response(200, json={"name": "antonio", "displayName": "Antonio"})

    async with JiraDataCenterClient(
        "https://jira.example.test",
        "top-secret",
        transport=httpx.MockTransport(handler),
    ) as client:
        user = await client.get_myself()
    assert user.name == "antonio"


@pytest.mark.asyncio
async def test_client_does_not_expose_jira_error_body() -> None:
    transport = httpx.MockTransport(
        lambda _: httpx.Response(401, json={"error": "token top-secret is invalid"})
    )
    async with JiraDataCenterClient(
        "https://jira.example.test", "top-secret", transport=transport
    ) as client:
        with pytest.raises(JiraError, match="credentials") as error:
            await client.get_myself()
    assert "top-secret" not in str(error.value)


@pytest.mark.asyncio
async def test_create_issue_posts_expected_data_once() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert json.loads(request.content)["fields"]["project"]["key"] == "DEMO"
        return httpx.Response(201, json={"id": "10002", "key": "DEMO-2", "fields": {}})

    async with JiraDataCenterClient(
        "https://jira.example.test",
        "top-secret",
        transport=httpx.MockTransport(handler),
    ) as client:
        issue = await client.create_issue(project_key="DEMO", summary="Login failure")
    assert issue.key == "DEMO-2"
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_write_timeout_is_never_retried() -> None:
    attempts = 0

    async def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timeout")

    async with JiraDataCenterClient(
        "https://jira.example.test",
        "top-secret",
        max_retries=5,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(JiraError, match="not retried"):
            await client.add_comment("DEMO-1", "hello")
    assert attempts == 1


@pytest.mark.asyncio
async def test_common_reads_and_controlled_writes_use_typed_endpoints() -> None:
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path == "/rest/api/2/project":
            return httpx.Response(200, json=[{"id": "1", "key": "DEMO", "name": "Demo"}])
        if request.url.path.endswith("/comment"):
            return httpx.Response(200, json={"comments": []})
        if request.url.path.endswith("/worklog"):
            return httpx.Response(200, json={"worklogs": []})
        return httpx.Response(204)

    async with JiraDataCenterClient(
        "https://jira.example.test", "top-secret", transport=httpx.MockTransport(handler)
    ) as client:
        projects = await client.list_projects()
        assert projects[0].key == "DEMO"
        assert await client.get_comments("DEMO-1") == []
        assert await client.get_worklogs("DEMO-1") == []
        await client.update_issue("DEMO-1", {"labels": ["pilot"]})
        await client.assign_issue("DEMO-1", "demo.user")
        await client.delete_issue("DEMO-1")

    assert [(request.method, request.url.path) for request in requests] == [
        ("GET", "/rest/api/2/project"),
        ("GET", "/rest/api/2/issue/DEMO-1/comment"),
        ("GET", "/rest/api/2/issue/DEMO-1/worklog"),
        ("PUT", "/rest/api/2/issue/DEMO-1"),
        ("PUT", "/rest/api/2/issue/DEMO-1/assignee"),
        ("DELETE", "/rest/api/2/issue/DEMO-1"),
    ]
