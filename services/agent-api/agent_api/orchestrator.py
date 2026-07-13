import hashlib
import json
import uuid
from datetime import datetime
from typing import Any, Protocol

import httpx
from agent_schemas import AgentMessageRequest
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .approvals import create_pending_approval
from .config import Settings
from .models import ConversationSession, User
from .policy import decide

TOOL_NAME_MAP = {
    "jira_search_issues": "jira.search_issues",
    "jira_list_projects": "jira.list_projects",
    "jira_get_issue": "jira.get_issue",
    "jira_get_transitions": "jira.get_transitions",
    "jira_get_comments": "jira.get_comments",
    "jira_get_worklogs": "jira.get_worklogs",
    "jira_create_issue": "jira.create_issue",
    "jira_add_comment": "jira.add_comment",
    "jira_transition_issue": "jira.transition_issue",
    "jira_update_issue": "jira.update_issue",
    "jira_assign_issue": "jira.assign_issue",
    "jira_delete_issue": "jira.delete_issue",
}

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "jira_search_issues",
            "description": "Search Jira issues visible to the authenticated user using JQL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "jql": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["jql"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_list_projects",
            "description": "List Jira projects visible to the authenticated user.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_get_issue",
            "description": "Get details for one Jira issue visible to the authenticated user.",
            "parameters": {
                "type": "object",
                "properties": {"issue_key": {"type": "string"}},
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_get_transitions",
            "description": (
                "List available workflow transitions for a Jira issue without executing one."
            ),
            "parameters": {
                "type": "object",
                "properties": {"issue_key": {"type": "string"}},
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_get_comments",
            "description": "List comments visible to the authenticated user for one Jira issue.",
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_get_worklogs",
            "description": "List worklogs visible to the authenticated user for one Jira issue.",
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 50},
                },
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_create_issue",
            "description": (
                "Propose creating one Jira issue. Execution always requires user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "project_key": {"type": "string"},
                    "summary": {"type": "string"},
                    "description": {"type": "string"},
                    "issue_type": {"type": "string", "default": "Task"},
                },
                "required": ["project_key", "summary"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_update_issue",
            "description": (
                "Propose updating allowed fields of one Jira issue. "
                "Execution always requires user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {"type": "string"},
                    "summary": {"type": "string"},
                    "description": {"type": "string"},
                    "labels": {"type": "array", "items": {"type": "string"}, "maxItems": 20},
                    "priority": {"type": "string"},
                    "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_assign_issue",
            "description": (
                "Propose assigning a Jira issue to a Jira username. "
                "Execution always requires user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {"issue_key": {"type": "string"}, "assignee": {"type": "string"}},
                "required": ["issue_key", "assignee"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_delete_issue",
            "description": (
                "Propose permanently deleting one Jira issue. This is high risk and "
                "requires an explicit destructive confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {"issue_key": {"type": "string"}},
                "required": ["issue_key"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_add_comment",
            "description": (
                "Propose adding a comment to Jira. Execution always requires user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {"type": "string"},
                    "comment": {"type": "string"},
                },
                "required": ["issue_key", "comment"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "jira_transition_issue",
            "description": (
                "Propose moving a Jira issue to a status. Execution requires user approval."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {"type": "string"},
                    "target_status": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["issue_key", "target_status", "reason"],
                "additionalProperties": False,
            },
        },
    },
]


class AgentRuntimeError(RuntimeError):
    pass


class JiraLinkRequired(AgentRuntimeError):
    pass


class ApprovalPending(AgentRuntimeError):
    def __init__(
        self,
        approval_id: uuid.UUID,
        summary: str,
        expires_at: datetime,
        risk_level: str = "medium",
    ) -> None:
        super().__init__(summary)
        self.approval_id = approval_id
        self.summary = summary
        self.expires_at = expires_at
        self.risk_level = risk_level


class AgentRuntime(Protocol):
    async def run(
        self,
        *,
        user_id: uuid.UUID,
        payload: AgentMessageRequest,
        request_id: str,
        session: AsyncSession,
    ) -> str: ...


async def ensure_user_and_session(session: AsyncSession, payload: AgentMessageRequest) -> uuid.UUID:
    user_statement = (
        insert(User)
        .values(
            aad_object_id=payload.actor.aad_object_id,
            email=payload.actor.email,
            display_name=payload.actor.display_name,
        )
        .on_conflict_do_update(
            index_elements=[User.aad_object_id],
            set_={
                "email": payload.actor.email,
                "display_name": payload.actor.display_name,
            },
        )
        .returning(User.id)
    )
    user_id = (await session.execute(user_statement)).scalar_one()
    session_statement = (
        insert(ConversationSession)
        .values(
            user_id=user_id,
            conversation_id=payload.teams.conversation_id,
            metadata_={"channel": "teams", "scope": payload.teams.scope},
        )
        .on_conflict_do_update(
            index_elements=[ConversationSession.conversation_id],
            set_={
                "user_id": user_id,
                "metadata": {"channel": "teams", "scope": payload.teams.scope},
            },
        )
    )
    await session.execute(session_statement)
    await session.commit()
    return user_id


class OpenClawRuntime:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def _complete(
        self, messages: list[dict[str, Any]], *, session_user: str, request_id: str
    ) -> dict[str, Any]:
        body = {
            "model": self.settings.openclaw_model,
            "user": session_user,
            "messages": messages,
            "tools": TOOLS,
            "tool_choice": "auto",
            "temperature": 0.1,
            "max_tokens": 1024,
            "stream": False,
            "parallel_tool_calls": False,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.openclaw_gateway_token.get_secret_value()}",
            "x-request-id": request_id,
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.settings.openclaw_url.rstrip("/"),
                timeout=httpx.Timeout(self.settings.agent_timeout_seconds),
            ) as client:
                response = await client.post("/chat/completions", headers=headers, json=body)
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise AgentRuntimeError("The language model is unavailable") from exc
        if response.is_error:
            raise AgentRuntimeError("The language model request failed")
        try:
            return response.json()["choices"][0]["message"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise AgentRuntimeError("The language model returned an invalid response") from exc

    async def _call_tool(
        self,
        *,
        user_id: uuid.UUID,
        payload: AgentMessageRequest,
        tool_name: str,
        arguments: dict[str, Any],
        request_id: str,
        session: AsyncSession,
    ) -> dict[str, Any]:
        internal_name = TOOL_NAME_MAP.get(tool_name)
        if internal_name is None:
            raise AgentRuntimeError("The model requested an unknown tool")
        policy = decide(internal_name)
        if not policy.allowed:
            raise AgentRuntimeError("The requested tool is not allowed in this context")
        if policy.requires_approval:
            try:
                approval = await create_pending_approval(
                    session,
                    user_id=user_id,
                    conversation_id=payload.teams.conversation_id,
                    tool_name=internal_name,
                    arguments=arguments,
                    ttl_seconds=self.settings.approval_ttl_seconds,
                )
            except LookupError as exc:
                raise JiraLinkRequired("Jira identity is not linked") from exc
            raise ApprovalPending(
                approval.id, approval.human_summary, approval.expires_at, policy.risk_level
            )
        broker_payload = {
            "actor": {"user_id": str(user_id), **payload.actor.model_dump()},
            "conversation": payload.teams.model_dump(),
            "arguments": arguments,
        }
        headers = {
            "Authorization": f"Bearer {self.settings.broker_internal_token.get_secret_value()}",
            "x-request-id": request_id,
        }
        try:
            async with httpx.AsyncClient(
                base_url=self.settings.jira_broker_url.rstrip("/"), timeout=httpx.Timeout(30)
            ) as client:
                response = await client.post(
                    f"/tools/{internal_name}", headers=headers, json=broker_payload
                )
        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            raise AgentRuntimeError("The Jira broker is unavailable") from exc
        if response.status_code == 409:
            raise JiraLinkRequired("Jira identity is not linked")
        if response.is_error:
            raise AgentRuntimeError("The Jira tool request failed")
        try:
            result = response.json()
            return result.get("data") or {}
        except (TypeError, ValueError) as exc:
            raise AgentRuntimeError("The Jira broker returned an invalid response") from exc

    async def run(
        self,
        *,
        user_id: uuid.UUID,
        payload: AgentMessageRequest,
        request_id: str,
        session: AsyncSession,
    ) -> str:
        session_material = f"{payload.teams.tenant_id}:{payload.teams.conversation_id}:{user_id}"
        session_user = "conv:" + hashlib.sha256(session_material.encode()).hexdigest()
        messages: list[dict[str, Any]] = [{"role": "user", "content": payload.message.text}]
        for _ in range(self.settings.llm_max_tool_calls + 1):
            assistant = await self._complete(
                messages, session_user=session_user, request_id=request_id
            )
            tool_calls = assistant.get("tool_calls") or []
            if not tool_calls:
                content = assistant.get("content")
                if not isinstance(content, str) or not content.strip():
                    raise AgentRuntimeError("The language model returned an empty response")
                return content.strip()
            if len(tool_calls) != 1:
                raise AgentRuntimeError("Parallel tool calls are disabled")
            tool_call = tool_calls[0]
            try:
                function = tool_call["function"]
                arguments = json.loads(function["arguments"])
                if not isinstance(arguments, dict):
                    raise TypeError
                call_id = str(tool_call["id"])
                name = str(function["name"])
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise AgentRuntimeError("The model produced an invalid tool call") from exc
            result = await self._call_tool(
                user_id=user_id,
                payload=payload,
                tool_name=name,
                arguments=arguments,
                request_id=request_id,
                session=session,
            )
            messages.append(assistant)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "content": json.dumps(result, separators=(",", ":"), default=str)[:30_000],
                }
            )
        raise AgentRuntimeError("The tool-call limit was exceeded")
