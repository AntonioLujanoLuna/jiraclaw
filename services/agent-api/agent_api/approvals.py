import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from agent_schemas import ApprovalActionRequest, ApprovalActionResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .models import ApprovalStatus, JiraIdentity, JiraIdentityStatus, PendingApproval, User
from .policy import decide


class CreateIssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}$")
    summary: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    issue_type: str = Field(default="Task", min_length=1, max_length=100)


class CommentArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")
    comment: str = Field(min_length=1, max_length=10_000)


class TransitionArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")
    target_status: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1_000)


class UpdateIssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")
    summary: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=10_000)
    labels: list[str] | None = Field(default=None, max_length=20)
    priority: str | None = Field(default=None, min_length=1, max_length=100)
    due_date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @model_validator(mode="after")
    def has_update(self) -> "UpdateIssueArguments":
        values = (self.summary, self.description, self.labels, self.priority, self.due_date)
        if all(value is None for value in values):
            raise ValueError("At least one supported field is required")
        if self.labels is not None and any(
            not label.strip() or len(label) > 255 for label in self.labels
        ):
            raise ValueError("Labels must be non-empty and at most 255 characters")
        return self


class AssignIssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")
    assignee: str = Field(pattern=r"^[A-Za-z0-9._@-]{1,255}$")


class DeleteIssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")


def requires_destructive_confirmation(tool_name: str) -> bool:
    return decide(tool_name).risk_level == "high"


def validate_and_summarize(tool_name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], str]:
    if tool_name == "jira.create_issue":
        parsed = CreateIssueArguments.model_validate(arguments)
        return parsed.model_dump(), (
            f"Create {parsed.issue_type} in {parsed.project_key}: {parsed.summary}"
        )
    if tool_name == "jira.add_comment":
        parsed = CommentArguments.model_validate(arguments)
        return parsed.model_dump(), f"Add a comment to {parsed.issue_key}"
    if tool_name == "jira.transition_issue":
        parsed = TransitionArguments.model_validate(arguments)
        return parsed.model_dump(), (
            f"Move {parsed.issue_key} to {parsed.target_status}: {parsed.reason}"
        )
    if tool_name == "jira.update_issue":
        parsed = UpdateIssueArguments.model_validate(arguments)
        fields = [
            name
            for name, value in parsed.model_dump(exclude={"issue_key"}).items()
            if value is not None
        ]
        return parsed.model_dump(), f"Update {parsed.issue_key}: {', '.join(fields)}"
    if tool_name == "jira.assign_issue":
        parsed = AssignIssueArguments.model_validate(arguments)
        return parsed.model_dump(), f"Assign {parsed.issue_key} to {parsed.assignee}"
    if tool_name == "jira.delete_issue":
        parsed = DeleteIssueArguments.model_validate(arguments)
        return parsed.model_dump(), f"PERMANENTLY DELETE Jira issue {parsed.issue_key}"
    raise ValueError("Write tool is not allowlisted")


async def create_pending_approval(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    ttl_seconds: int,
) -> PendingApproval:
    identity_id = await session.scalar(
        select(JiraIdentity.id).where(
            JiraIdentity.user_id == user_id,
            JiraIdentity.status == JiraIdentityStatus.active,
        )
    )
    if identity_id is None:
        raise LookupError("Jira identity is not linked")
    validated, summary = validate_and_summarize(tool_name, arguments)
    approval = PendingApproval(
        user_id=user_id,
        conversation_id=conversation_id,
        tool_name=tool_name,
        tool_arguments=validated,
        human_summary=summary,
        status=ApprovalStatus.pending,
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
    )
    session.add(approval)
    await session.commit()
    await session.refresh(approval)
    return approval


async def _resolve_user(session: AsyncSession, aad_object_id: str) -> uuid.UUID:
    user_id = await session.scalar(select(User.id).where(User.aad_object_id == aad_object_id))
    if user_id is None:
        raise LookupError("User is not known")
    return user_id


async def _owned_approval(
    session: AsyncSession,
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
) -> PendingApproval:
    user_id = await _resolve_user(session, payload.actor.aad_object_id)
    approval = await session.scalar(
        select(PendingApproval).where(
            PendingApproval.id == approval_id,
            PendingApproval.user_id == user_id,
            PendingApproval.conversation_id == payload.teams.conversation_id,
        )
    )
    if approval is None:
        raise LookupError("Approval was not found for this user and conversation")
    return approval


async def reject_approval(
    session: AsyncSession,
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
) -> ApprovalActionResponse:
    approval = await _owned_approval(session, approval_id, payload)
    now = datetime.now(UTC)
    status = ApprovalStatus.rejected if approval.expires_at > now else ApprovalStatus.expired
    result = await session.execute(
        update(PendingApproval)
        .where(PendingApproval.id == approval.id, PendingApproval.status == ApprovalStatus.pending)
        .values(status=status)
        .returning(PendingApproval.id)
    )
    if result.scalar_one_or_none() is None:
        await session.rollback()
        raise ValueError("Approval is expired or has already been decided")
    canonical = json.dumps(approval.tool_arguments, sort_keys=True, separators=(",", ":"))
    await session.execute(
        text(
            """
            INSERT INTO audit_events
                (id, actor_user_id, tool_name, arguments_hash, arguments_redacted,
                 approval_id, result)
            VALUES
                (:id, :actor_user_id, :tool_name, :arguments_hash,
                 CAST(:redacted AS jsonb), :approval_id, :result)
            """
        ),
        {
            "id": uuid.uuid4(),
            "actor_user_id": approval.user_id,
            "tool_name": approval.tool_name,
            "arguments_hash": hashlib.sha256(canonical.encode()).hexdigest(),
            "redacted": json.dumps({"approval_id": str(approval.id)}),
            "approval_id": approval.id,
            "result": status.value,
        },
    )
    await session.commit()
    text_value = "Action rejected; Jira was not changed."
    if status == ApprovalStatus.expired:
        text_value = "Approval expired; Jira was not changed."
    return ApprovalActionResponse(approval_id=approval.id, status=status.value, text=text_value)


async def approve_and_execute(
    session: AsyncSession,
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
    settings: Settings,
    request_id: str,
) -> ApprovalActionResponse:
    approval = await _owned_approval(session, approval_id, payload)
    if (
        requires_destructive_confirmation(approval.tool_name)
        and not payload.destructive_confirmation
    ):
        raise ValueError("This destructive Jira action requires explicit confirmation")
    broker_payload = {
        "actor": {"user_id": str(approval.user_id), **payload.actor.model_dump()},
        "conversation": payload.teams.model_dump(),
        "arguments": {},
        "approval_id": str(approval.id),
    }
    headers = {
        "Authorization": f"Bearer {settings.broker_internal_token.get_secret_value()}",
        "x-request-id": request_id,
    }
    try:
        async with httpx.AsyncClient(
            base_url=settings.jira_broker_url.rstrip("/"), timeout=httpx.Timeout(45)
        ) as client:
            response = await client.post(
                f"/tools/{approval.tool_name}", headers=headers, json=broker_payload
            )
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        raise RuntimeError("The Jira broker is unavailable; approval remains pending") from exc
    if response.status_code == 409:
        raise ValueError("Approval is expired or has already been decided")
    if response.is_error:
        await session.refresh(approval)
        if approval.status == ApprovalStatus.failed:
            return ApprovalActionResponse(
                approval_id=approval.id,
                status="failed",
                text="The Jira action failed or its outcome is unknown; it was not retried.",
            )
        raise RuntimeError("The approved Jira action could not be completed")
    return ApprovalActionResponse(
        approval_id=approval.id,
        status="executed",
        text=f"Completed: {approval.human_summary}",
    )
