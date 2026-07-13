from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UserIdentity(StrictModel):
    aad_object_id: str = Field(min_length=1)
    email: str = Field(min_length=3)
    display_name: str = Field(min_length=1)


class ActorContext(UserIdentity):
    user_id: UUID | None = None


class TeamsContext(StrictModel):
    tenant_id: str
    conversation_id: str
    channel_id: str | None = None
    scope: Literal["personal", "groupChat", "channel"]


class MessageBody(StrictModel):
    text: str = Field(min_length=1, max_length=32_000)
    attachments: list[dict[str, Any]] = Field(default_factory=list)


class AgentMessageRequest(StrictModel):
    message: MessageBody
    actor: UserIdentity
    teams: TeamsContext


class ApprovalCard(StrictModel):
    approval_id: UUID
    summary: str
    expires_at: datetime
    risk_level: Literal["medium", "high"] = "medium"


class AgentMessageResponse(StrictModel):
    type: Literal["message"] = "message"
    text: str
    approval_card: ApprovalCard | None = None
    request_id: str | None = None


class ToolCallRequest(StrictModel):
    actor: ActorContext
    conversation: TeamsContext
    arguments: dict[str, Any]
    approval_id: UUID | None = None


class ToolCallResponse(StrictModel):
    ok: bool
    data: dict[str, Any] | None = None
    error_code: str | None = None
    message: str | None = None


class PolicyDecision(StrictModel):
    allowed: bool
    requires_approval: bool
    reason: str
    risk_level: Literal["low", "medium", "high"]


class ApprovalRequest(StrictModel):
    user_id: UUID
    conversation_id: str
    tool_name: str
    tool_arguments: dict[str, Any]
    human_summary: str
    expires_at: datetime


class ApprovalDecision(StrictModel):
    approval_id: UUID
    decision: Literal["approved", "rejected"]
    decided_at: datetime


class ApprovalActionRequest(StrictModel):
    actor: UserIdentity
    teams: TeamsContext
    destructive_confirmation: bool = False


class ApprovalActionResponse(StrictModel):
    approval_id: UUID
    status: Literal["rejected", "executed", "failed", "expired"]
    text: str
