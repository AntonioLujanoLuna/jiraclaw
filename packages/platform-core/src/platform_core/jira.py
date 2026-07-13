import asyncio
from collections.abc import Collection
from typing import Any
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field


class JiraModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class JiraUser(JiraModel):
    name: str
    display_name: str | None = Field(default=None, alias="displayName")
    email_address: str | None = Field(default=None, alias="emailAddress")
    active: bool = True


class JiraIssue(JiraModel):
    id: str
    key: str
    fields: dict[str, Any] = Field(default_factory=dict)


class JiraSearchResult(JiraModel):
    start_at: int = Field(default=0, alias="startAt")
    max_results: int = Field(default=0, alias="maxResults")
    total: int = 0
    issues: list[JiraIssue] = Field(default_factory=list)


class JiraTransition(JiraModel):
    id: str
    name: str
    to: dict[str, Any] = Field(default_factory=dict)


class JiraProject(JiraModel):
    id: str
    key: str
    name: str


class JiraComment(JiraModel):
    id: str
    body: Any = ""
    author: dict[str, Any] = Field(default_factory=dict)
    created: str | None = None
    updated: str | None = None


class JiraWorklog(JiraModel):
    id: str
    time_spent_seconds: int | None = Field(default=None, alias="timeSpentSeconds")
    comment: Any = ""
    author: dict[str, Any] = Field(default_factory=dict)
    started: str | None = None


class JiraError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_jira_base_url(
    base_url: str, allowed_hosts: Collection[str], *, allow_http: bool = False
) -> str:
    parsed = urlparse(base_url)
    allowed = {host.casefold() for host in allowed_hosts if host}
    if parsed.scheme not in ({"https", "http"} if allow_http else {"https"}):
        raise ValueError("Jira base URL must use HTTPS")
    if not parsed.hostname or parsed.hostname.casefold() not in allowed:
        raise ValueError("Jira host is not allowlisted")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Jira base URL contains unsupported components")
    return base_url.rstrip("/")


class JiraDataCenterClient:
    def __init__(
        self,
        base_url: str,
        pat: str,
        *,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._max_retries = max_retries
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {pat}", "Accept": "application/json"},
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            transport=transport,
        )

    async def __aenter__(self) -> "JiraDataCenterClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.get(path, params=params)
            except (httpx.ConnectError, httpx.ReadTimeout) as exc:
                if attempt == self._max_retries:
                    raise JiraError("Jira is temporarily unavailable") from exc
                await asyncio.sleep(0.1 * (2**attempt))
                continue
            if response.status_code in {429, 502, 503, 504} and attempt < self._max_retries:
                await asyncio.sleep(0.1 * (2**attempt))
                continue
            return self._decode(response)
        raise JiraError("Jira request failed")

    async def _post(self, path: str, *, json: dict[str, Any]) -> Any:
        """Execute a non-idempotent Jira write exactly once."""
        try:
            response = await self._client.post(path, json=json)
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            raise JiraError("Jira write outcome is unknown; the request was not retried") from exc
        if response.status_code == 204:
            return {}
        return self._decode(response)

    async def _put(self, path: str, *, json: dict[str, Any]) -> Any:
        """Execute a non-idempotent Jira write exactly once."""
        try:
            response = await self._client.put(path, json=json)
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            raise JiraError("Jira write outcome is unknown; the request was not retried") from exc
        if response.status_code == 204:
            return {}
        return self._decode(response)

    async def _delete(self, path: str) -> Any:
        """Execute a destructive Jira request exactly once."""
        try:
            response = await self._client.delete(path)
        except (httpx.ConnectError, httpx.ReadTimeout) as exc:
            raise JiraError("Jira write outcome is unknown; the request was not retried") from exc
        if response.status_code == 204:
            return {}
        return self._decode(response)

    @staticmethod
    def _decode(response: httpx.Response) -> Any:
        if response.is_redirect:
            raise JiraError("Jira redirects are not allowed", status_code=response.status_code)
        if response.is_error:
            message = "Jira rejected the request"
            if response.status_code in {401, 403}:
                message = "Jira credentials are invalid or lack permission"
            elif response.status_code == 404:
                message = "Jira resource was not found"
            raise JiraError(message, status_code=response.status_code)
        try:
            return response.json()
        except ValueError as exc:
            raise JiraError("Jira returned an invalid response") from exc

    async def get_myself(self) -> JiraUser:
        return JiraUser.model_validate(await self._get("/rest/api/2/myself"))

    async def search_issues(self, jql: str, max_results: int = 25) -> JiraSearchResult:
        bounded = max(1, min(max_results, 50))
        data = await self._get(
            "/rest/api/2/search",
            params={
                "jql": jql,
                "maxResults": bounded,
                "fields": "summary,status,assignee,priority,issuetype,updated",
            },
        )
        return JiraSearchResult.model_validate(data)

    async def get_issue(self, key: str) -> JiraIssue:
        data = await self._get(
            f"/rest/api/2/issue/{key}",
            params={
                "fields": "summary,description,status,assignee,reporter,priority,issuetype,updated"
            },
        )
        return JiraIssue.model_validate(data)

    async def get_transitions(self, key: str) -> list[JiraTransition]:
        data = await self._get(f"/rest/api/2/issue/{key}/transitions")
        return [JiraTransition.model_validate(item) for item in data.get("transitions", [])]

    async def list_projects(self) -> list[JiraProject]:
        data = await self._get("/rest/api/2/project")
        if not isinstance(data, list):
            raise JiraError("Jira returned an invalid projects response")
        return [JiraProject.model_validate(item) for item in data]

    async def get_comments(self, key: str, max_results: int = 50) -> list[JiraComment]:
        data = await self._get(
            f"/rest/api/2/issue/{key}/comment", params={"maxResults": max(1, min(max_results, 50))}
        )
        if not isinstance(data, dict):
            raise JiraError("Jira returned an invalid comments response")
        return [JiraComment.model_validate(item) for item in data.get("comments", [])]

    async def get_worklogs(self, key: str, max_results: int = 50) -> list[JiraWorklog]:
        data = await self._get(
            f"/rest/api/2/issue/{key}/worklog", params={"maxResults": max(1, min(max_results, 50))}
        )
        if not isinstance(data, dict):
            raise JiraError("Jira returned an invalid worklogs response")
        return [JiraWorklog.model_validate(item) for item in data.get("worklogs", [])]

    async def create_issue(
        self,
        *,
        project_key: str,
        summary: str,
        description: str | None = None,
        issue_type: str = "Task",
    ) -> JiraIssue:
        fields: dict[str, Any] = {
            "project": {"key": project_key},
            "summary": summary,
            "issuetype": {"name": issue_type},
        }
        if description:
            fields["description"] = description
        data = await self._post("/rest/api/2/issue", json={"fields": fields})
        return JiraIssue.model_validate(data)

    async def add_comment(self, key: str, body: str) -> dict[str, Any]:
        data = await self._post(f"/rest/api/2/issue/{key}/comment", json={"body": body})
        return data if isinstance(data, dict) else {}

    async def update_issue(self, key: str, fields: dict[str, Any]) -> None:
        await self._put(f"/rest/api/2/issue/{key}", json={"fields": fields})

    async def assign_issue(self, key: str, assignee: str) -> None:
        await self._put(f"/rest/api/2/issue/{key}/assignee", json={"name": assignee})

    async def delete_issue(self, key: str) -> None:
        await self._delete(f"/rest/api/2/issue/{key}")

    async def transition_issue(
        self, key: str, transition_id: str, *, comment: str | None = None
    ) -> None:
        payload: dict[str, Any] = {"transition": {"id": transition_id}}
        if comment:
            payload["update"] = {"comment": [{"add": {"body": comment}}]}
        await self._post(f"/rest/api/2/issue/{key}/transitions", json=payload)
