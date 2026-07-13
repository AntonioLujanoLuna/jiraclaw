import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from typing import Any

from agent_schemas import ToolCallRequest, ToolCallResponse
from platform_core import JiraDataCenterClient, JiraError, VaultClient, VaultError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings

ISSUE_KEY_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,31}-[1-9][0-9]*$")


class SearchArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    jql: str = Field(min_length=1, max_length=2_000)
    max_results: int = Field(default=25, ge=1, le=50)


class ListProjectsArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issue_key: str

    def validated_key(self) -> str:
        key = self.issue_key.strip().upper()
        if not ISSUE_KEY_PATTERN.fullmatch(key):
            raise ValueError("Invalid Jira issue key")
        return key


class PaginatedIssueArguments(IssueArguments):
    max_results: int = Field(default=50, ge=1, le=50)


class CreateIssueArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_key: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,31}$")
    summary: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10_000)
    issue_type: str = Field(default="Task", min_length=1, max_length=100)


class CommentArguments(IssueArguments):
    comment: str = Field(min_length=1, max_length=10_000)


class TransitionArguments(IssueArguments):
    target_status: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=1_000)


class UpdateIssueArguments(IssueArguments):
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

    def jira_fields(self) -> dict[str, Any]:
        fields: dict[str, Any] = {}
        if self.summary is not None:
            fields["summary"] = self.summary
        if self.description is not None:
            fields["description"] = self.description
        if self.labels is not None:
            fields["labels"] = self.labels
        if self.priority is not None:
            fields["priority"] = {"name": self.priority}
        if self.due_date is not None:
            fields["duedate"] = self.due_date
        return fields


class AssignIssueArguments(IssueArguments):
    assignee: str = Field(pattern=r"^[A-Za-z0-9._@-]{1,255}$")


class DeleteIssueArguments(IssueArguments):
    pass


@dataclass(frozen=True)
class ResolvedIdentity:
    jira_base_url: str
    secret_ref: str


async def resolve_identity(session: AsyncSession, user_id: uuid.UUID) -> ResolvedIdentity:
    result = await session.execute(
        text(
            """
            SELECT jira_base_url, secret_ref
            FROM jira_identities
            WHERE user_id = :user_id AND status = 'active'
            """
        ),
        {"user_id": user_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise LookupError("Jira identity is not linked")
    return ResolvedIdentity(jira_base_url=row["jira_base_url"], secret_ref=row["secret_ref"])


async def record_audit(
    session: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    tool_name: str,
    arguments: dict[str, Any],
    redacted: dict[str, Any],
    result: str,
    error_code: str | None = None,
    approval_id: uuid.UUID | None = None,
) -> None:
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":"), default=str)
    await session.execute(
        text(
            """
            INSERT INTO audit_events
                (id, actor_user_id, tool_name, arguments_hash,
                 arguments_redacted, approval_id, result, error_code)
            VALUES
                (:id, :actor_user_id, :tool_name, :arguments_hash,
                 CAST(:redacted AS jsonb), :approval_id, :result, :error_code)
            """
        ),
        {
            "id": uuid.uuid4(),
            "actor_user_id": actor_user_id,
            "tool_name": tool_name,
            "arguments_hash": hashlib.sha256(canonical.encode()).hexdigest(),
            "redacted": json.dumps(redacted),
            "approval_id": approval_id,
            "result": result,
            "error_code": error_code,
        },
    )
    await session.commit()


async def execute_read_tool(
    tool_name: str,
    request: ToolCallRequest,
    session: AsyncSession,
    settings: Settings,
) -> ToolCallResponse:
    if request.actor.user_id is None:
        raise ValueError("actor.user_id is required")
    actor_id = request.actor.user_id

    if tool_name == "jira.search_issues":
        parsed = SearchArguments.model_validate(request.arguments)
        redacted = {
            "jql_sha256": hashlib.sha256(parsed.jql.encode()).hexdigest(),
            "max_results": parsed.max_results,
        }
    elif tool_name == "jira.list_projects":
        parsed = ListProjectsArguments.model_validate(request.arguments)
        redacted = {}
    elif tool_name in {"jira.get_comments", "jira.get_worklogs"}:
        parsed = PaginatedIssueArguments.model_validate(request.arguments)
        redacted = {"issue_key": parsed.validated_key(), "max_results": parsed.max_results}
    else:
        parsed = IssueArguments.model_validate(request.arguments)
        redacted = {"issue_key": parsed.validated_key()}

    try:
        identity = await resolve_identity(session, actor_id)
    except LookupError:
        await record_audit(
            session,
            actor_user_id=actor_id,
            tool_name=tool_name,
            arguments=request.arguments,
            redacted=redacted,
            result="failed",
            error_code="JiraIdentityNotLinked",
        )
        raise

    try:
        async with VaultClient(
            settings.vault_addr,
            settings.vault_auth_token(),
            mount=settings.vault_mount,
        ) as vault:
            secret = await vault.get_secret(identity.secret_ref)
        pat = secret.get("pat")
        if not isinstance(pat, str) or not pat:
            raise VaultError("Jira credential is missing")
        async with JiraDataCenterClient(
            identity.jira_base_url, pat, timeout_seconds=settings.jira_timeout_seconds
        ) as jira:
            if tool_name == "jira.search_issues":
                assert isinstance(parsed, SearchArguments)
                value = await jira.search_issues(parsed.jql, parsed.max_results)
                data = value.model_dump(by_alias=True)
            elif tool_name == "jira.list_projects":
                value = await jira.list_projects()
                data = {"projects": [item.model_dump(by_alias=True) for item in value]}
            elif tool_name == "jira.get_issue":
                assert isinstance(parsed, IssueArguments)
                value = await jira.get_issue(parsed.validated_key())
                data = value.model_dump(by_alias=True)
            elif tool_name == "jira.get_transitions":
                assert isinstance(parsed, IssueArguments)
                value = await jira.get_transitions(parsed.validated_key())
                data = {"transitions": [item.model_dump(by_alias=True) for item in value]}
            elif tool_name == "jira.get_comments":
                assert isinstance(parsed, PaginatedIssueArguments)
                value = await jira.get_comments(parsed.validated_key(), parsed.max_results)
                data = {"comments": [item.model_dump(by_alias=True) for item in value]}
            elif tool_name == "jira.get_worklogs":
                assert isinstance(parsed, PaginatedIssueArguments)
                value = await jira.get_worklogs(parsed.validated_key(), parsed.max_results)
                data = {"worklogs": [item.model_dump(by_alias=True) for item in value]}
            else:
                raise ValueError("Tool is not allowlisted")
    except (JiraError, VaultError) as exc:
        await record_audit(
            session,
            actor_user_id=actor_id,
            tool_name=tool_name,
            arguments=request.arguments,
            redacted=redacted,
            result="failed",
            error_code=type(exc).__name__,
        )
        raise

    await record_audit(
        session,
        actor_user_id=actor_id,
        tool_name=tool_name,
        arguments=request.arguments,
        redacted=redacted,
        result="success",
    )
    return ToolCallResponse(ok=True, data=data)


async def claim_approval(
    session: AsyncSession,
    *,
    approval_id: uuid.UUID,
    actor_id: uuid.UUID,
    conversation_id: str,
    tool_name: str,
) -> dict[str, Any]:
    result = await session.execute(
        text(
            """
            UPDATE pending_approvals
            SET status = 'approved'
            WHERE id = :approval_id
              AND user_id = :actor_id
              AND conversation_id = :conversation_id
              AND tool_name = :tool_name
              AND status = 'pending'
              AND expires_at > now()
            RETURNING tool_arguments
            """
        ),
        {
            "approval_id": approval_id,
            "actor_id": actor_id,
            "conversation_id": conversation_id,
            "tool_name": tool_name,
        },
    )
    row = result.mappings().one_or_none()
    if row is None:
        await session.execute(
            text(
                """
                UPDATE pending_approvals
                SET status = 'expired'
                WHERE id = :approval_id AND status = 'pending' AND expires_at <= now()
                """
            ),
            {"approval_id": approval_id},
        )
        await session.commit()
        raise LookupError("Approval is invalid, expired, or already used")
    await session.commit()
    return dict(row["tool_arguments"])


async def set_approval_status(session: AsyncSession, approval_id: uuid.UUID, status: str) -> None:
    await session.execute(
        text("UPDATE pending_approvals SET status = :status WHERE id = :approval_id"),
        {"status": status, "approval_id": approval_id},
    )


async def execute_write_tool(
    tool_name: str,
    request: ToolCallRequest,
    session: AsyncSession,
    settings: Settings,
) -> ToolCallResponse:
    if request.actor.user_id is None:
        raise ValueError("actor.user_id is required")
    if request.approval_id is None:
        raise ValueError("approval_id is required for Jira writes")
    actor_id = request.actor.user_id
    arguments = await claim_approval(
        session,
        approval_id=request.approval_id,
        actor_id=actor_id,
        conversation_id=request.conversation.conversation_id,
        tool_name=tool_name,
    )

    try:
        if tool_name == "jira.create_issue":
            parsed: (
                CreateIssueArguments
                | CommentArguments
                | TransitionArguments
                | UpdateIssueArguments
                | AssignIssueArguments
                | DeleteIssueArguments
            ) = CreateIssueArguments.model_validate(arguments)
            redacted = {
                "project_key": parsed.project_key,
                "summary_sha256": hashlib.sha256(parsed.summary.encode()).hexdigest(),
                "issue_type": parsed.issue_type,
            }
        elif tool_name == "jira.add_comment":
            parsed = CommentArguments.model_validate(arguments)
            redacted = {
                "issue_key": parsed.validated_key(),
                "comment_sha256": hashlib.sha256(parsed.comment.encode()).hexdigest(),
            }
        elif tool_name == "jira.transition_issue":
            parsed = TransitionArguments.model_validate(arguments)
            redacted = {
                "issue_key": parsed.validated_key(),
                "target_status": parsed.target_status,
                "reason_sha256": hashlib.sha256(parsed.reason.encode()).hexdigest(),
            }
        elif tool_name == "jira.update_issue":
            parsed = UpdateIssueArguments.model_validate(arguments)
            redacted = {
                "issue_key": parsed.validated_key(),
                "fields": sorted(parsed.jira_fields()),
            }
        elif tool_name == "jira.assign_issue":
            parsed = AssignIssueArguments.model_validate(arguments)
            redacted = {"issue_key": parsed.validated_key(), "assignee": parsed.assignee}
        elif tool_name == "jira.delete_issue":
            parsed = DeleteIssueArguments.model_validate(arguments)
            redacted = {"issue_key": parsed.validated_key()}
        else:
            raise ValueError("Write tool is not allowlisted")
    except (ValidationError, ValueError) as exc:
        await set_approval_status(session, request.approval_id, "failed")
        await record_audit(
            session,
            actor_user_id=actor_id,
            tool_name=tool_name,
            arguments=arguments,
            redacted={"approval_id": str(request.approval_id)},
            result="failed",
            error_code=type(exc).__name__,
            approval_id=request.approval_id,
        )
        raise

    try:
        identity = await resolve_identity(session, actor_id)
        async with VaultClient(
            settings.vault_addr,
            settings.vault_auth_token(),
            mount=settings.vault_mount,
        ) as vault:
            secret = await vault.get_secret(identity.secret_ref)
        pat = secret.get("pat")
        if not isinstance(pat, str) or not pat:
            raise VaultError("Jira credential is missing")
        async with JiraDataCenterClient(
            identity.jira_base_url, pat, timeout_seconds=settings.jira_timeout_seconds
        ) as jira:
            if isinstance(parsed, CreateIssueArguments):
                issue = await jira.create_issue(**parsed.model_dump())
                data = issue.model_dump(by_alias=True)
            elif isinstance(parsed, CommentArguments):
                comment = await jira.add_comment(parsed.validated_key(), parsed.comment)
                data = {"issue_key": parsed.validated_key(), "comment": comment}
            elif isinstance(parsed, TransitionArguments):
                transitions = await jira.get_transitions(parsed.validated_key())
                transition = next(
                    (
                        item
                        for item in transitions
                        if item.name.casefold() == parsed.target_status.casefold()
                        or str(item.to.get("name", "")).casefold()
                        == parsed.target_status.casefold()
                    ),
                    None,
                )
                if transition is None:
                    raise JiraError("Requested Jira transition is not available")
                await jira.transition_issue(
                    parsed.validated_key(), transition.id, comment=parsed.reason
                )
                data = {
                    "issue_key": parsed.validated_key(),
                    "target_status": transition.to.get("name") or transition.name,
                }
            elif isinstance(parsed, UpdateIssueArguments):
                await jira.update_issue(parsed.validated_key(), parsed.jira_fields())
                data = {
                    "issue_key": parsed.validated_key(),
                    "updated_fields": sorted(parsed.jira_fields()),
                }
            elif isinstance(parsed, AssignIssueArguments):
                await jira.assign_issue(parsed.validated_key(), parsed.assignee)
                data = {"issue_key": parsed.validated_key(), "assignee": parsed.assignee}
            else:
                assert isinstance(parsed, DeleteIssueArguments)
                await jira.delete_issue(parsed.validated_key())
                data = {"issue_key": parsed.validated_key(), "deleted": True}
    except (JiraError, VaultError, LookupError) as exc:
        await set_approval_status(session, request.approval_id, "failed")
        await record_audit(
            session,
            actor_user_id=actor_id,
            tool_name=tool_name,
            arguments=arguments,
            redacted=redacted,
            result="failed",
            error_code=type(exc).__name__,
            approval_id=request.approval_id,
        )
        raise

    await set_approval_status(session, request.approval_id, "executed")
    await record_audit(
        session,
        actor_user_id=actor_id,
        tool_name=tool_name,
        arguments=arguments,
        redacted=redacted,
        result="success",
        approval_id=request.approval_id,
    )
    return ToolCallResponse(ok=True, data=data)
