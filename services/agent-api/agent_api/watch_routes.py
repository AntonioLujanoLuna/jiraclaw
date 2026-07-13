import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from agent_schemas import ApprovalActionRequest
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings, get_settings
from .db import get_session
from .main_auth import require_internal_token
from .models import JiraWatch, TeamsConversationReference, User

router = APIRouter(
    prefix="/api/watches", tags=["jira-watches"], dependencies=[Depends(require_internal_token)]
)
runner_router = APIRouter(prefix="/internal/watches", tags=["watch-runner"])


class WatchCreate(ApprovalActionRequest):
    model_config = ConfigDict(extra="forbid")
    jql: str = Field(min_length=1, max_length=2_000)
    timezone: str = Field(default="Europe/Madrid", min_length=1, max_length=64)
    weekday: int = Field(default=0, ge=0, le=6, description="Monday is 0")
    hour: int = Field(default=9, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    reference: dict[str, object]


class WatchResponse(BaseModel):
    id: uuid.UUID
    jql: str
    timezone: str
    weekday: int
    hour: int
    minute: int
    next_run_at: datetime


def _next_run(now: datetime, timezone: str, weekday: int, hour: int, minute: int) -> datetime:
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError("Invalid IANA timezone") from exc
    local_now = now.astimezone(zone)
    days = (weekday - local_now.weekday()) % 7
    candidate = (local_now + timedelta(days=days)).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate <= local_now:
        candidate += timedelta(days=7)
    return candidate.astimezone(UTC)


def _updates_query(jql: str, since: datetime) -> str:
    """Add the watermark predicate without placing it after an ORDER BY clause."""
    parts = re.split(r"\s+order\s+by\s+", jql.strip(), maxsplit=1, flags=re.IGNORECASE)
    predicate = f'({parts[0]}) AND updated >= "{since.strftime("%Y/%m/%d %H:%M")}"'
    return predicate if len(parts) == 1 else f"{predicate} ORDER BY {parts[1]}"


async def _user_id(session: AsyncSession, aad_object_id: str) -> uuid.UUID:
    user_id = await session.scalar(select(User.id).where(User.aad_object_id == aad_object_id))
    if user_id is None:
        raise LookupError("User is not known")
    return user_id


async def _store_reference(
    session: AsyncSession, *, user_id: uuid.UUID, payload: WatchCreate
) -> None:
    reference = payload.reference
    service_url = reference.get("serviceUrl")
    bot_id = reference.get("bot")
    if not isinstance(service_url, str) or not service_url or not isinstance(bot_id, dict):
        raise ValueError("Invalid Teams conversation reference")
    bot_id_value = bot_id.get("id")
    if not isinstance(bot_id_value, str) or not bot_id_value:
        raise ValueError("Invalid Teams bot reference")
    existing = await session.scalar(
        select(TeamsConversationReference).where(
            TeamsConversationReference.conversation_id == payload.teams.conversation_id
        )
    )
    if existing is None:
        session.add(
            TeamsConversationReference(
                user_id=user_id,
                conversation_id=payload.teams.conversation_id,
                service_url=service_url,
                tenant_id=payload.teams.tenant_id,
                bot_id=bot_id_value,
                reference=reference,
            )
        )
    else:
        existing.user_id = user_id
        existing.service_url = service_url
        existing.tenant_id = payload.teams.tenant_id
        existing.bot_id = bot_id_value
        existing.reference = reference


@router.post("", response_model=WatchResponse, status_code=status.HTTP_201_CREATED)
async def create_watch(
    payload: WatchCreate,
    session: AsyncSession = Depends(get_session),
) -> WatchResponse:
    if payload.teams.scope != "personal":
        raise HTTPException(
            status_code=400, detail="Jira watches are available only in personal chats"
        )
    try:
        next_run = _next_run(
            datetime.now(UTC), payload.timezone, payload.weekday, payload.hour, payload.minute
        )
        user_id = await _user_id(session, payload.actor.aad_object_id)
        await _store_reference(session, user_id=user_id, payload=payload)
    except (LookupError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    watch = JiraWatch(
        user_id=user_id,
        conversation_id=payload.teams.conversation_id,
        jql=payload.jql,
        timezone=payload.timezone,
        weekday=payload.weekday,
        hour=payload.hour,
        minute=payload.minute,
        next_run_at=next_run,
    )
    session.add(watch)
    await session.commit()
    await session.refresh(watch)
    return WatchResponse.model_validate(watch, from_attributes=True)


async def _require_runner(
    x_watch_runner_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if x_watch_runner_token is None or not secrets.compare_digest(
        x_watch_runner_token, settings.watch_runner_token.get_secret_value()
    ):
        raise HTTPException(status_code=401, detail="Invalid watch runner token")


@runner_router.post("/run", dependencies=[Depends(_require_runner)])
async def run_due_watches(
    session: AsyncSession = Depends(get_session), settings: Settings = Depends(get_settings)
) -> dict[str, int]:
    now = datetime.now(UTC)
    watches = list(
        (
            await session.scalars(
                select(JiraWatch)
                .where(JiraWatch.enabled.is_(True), JiraWatch.next_run_at <= now)
                .with_for_update(skip_locked=True)
            )
        ).all()
    )
    delivered = 0
    for watch in watches:
        reference = await session.scalar(
            select(TeamsConversationReference).where(
                TeamsConversationReference.conversation_id == watch.conversation_id
            )
        )
        if reference is None:
            continue
        since = watch.last_run_at or (now - timedelta(days=7))
        query = _updates_query(watch.jql, since)
        payload = {
            "actor": {
                "user_id": str(watch.user_id),
                "aad_object_id": "watch-runner",
                "email": "watch-runner@internal",
                "display_name": "Watch runner",
            },
            "conversation": {
                "tenant_id": reference.tenant_id,
                "conversation_id": watch.conversation_id,
                "scope": "personal",
            },
            "arguments": {"jql": query, "max_results": 50},
        }
        headers = {"Authorization": f"Bearer {settings.broker_internal_token.get_secret_value()}"}
        try:
            async with httpx.AsyncClient(
                base_url=settings.jira_broker_url.rstrip("/"), timeout=30
            ) as client:
                result = await client.post(
                    "/tools/jira.search_issues", json=payload, headers=headers
                )
            result.raise_for_status()
            issues = result.json().get("data", {}).get("issues", [])
            text = (
                "Weekly Jira watch: no matching updates."
                if not issues
                else "Weekly Jira watch updates: "
                + ", ".join(str(issue.get("key", "issue")) for issue in issues[:10])
            )
            async with httpx.AsyncClient(
                base_url=settings.teams_bot_url.rstrip("/"), timeout=30
            ) as client:
                bot_token = settings.agent_api_internal_token.get_secret_value()
                delivery = await client.post(
                    "/internal/proactive",
                    headers={"Authorization": f"Bearer {bot_token}"},
                    json={"reference": reference.reference, "text": text},
                )
            delivery.raise_for_status()
            watch.last_run_at = now
            watch.next_run_at = _next_run(
                now, watch.timezone, watch.weekday, watch.hour, watch.minute
            )
            delivered += 1
        except httpx.HTTPError:
            continue
    await session.commit()
    return {"due": len(watches), "delivered": delivered}
