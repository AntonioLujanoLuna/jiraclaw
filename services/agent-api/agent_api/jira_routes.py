import hashlib
import json
import secrets
from pathlib import Path
from typing import Annotated, Any

from agent_schemas import ApprovalActionRequest, UserIdentity
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from platform_core import JiraError, VaultError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings, get_settings
from .db import get_session
from .jira_identity import get_jira_identity_status, link_jira_identity, unlink_jira_identity
from .main_auth import require_internal_token

router = APIRouter(
    prefix="/api/jira",
    tags=["jira-identity"],
    dependencies=[Depends(require_internal_token)],
)
public_router = APIRouter(tags=["jira-link-page"])


class JiraLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: UserIdentity
    jira_base_url: str
    pat: SecretStr = Field(min_length=8)


class JiraLinkSessionResponse(BaseModel):
    url: str
    expires_in_seconds: int


class JiraLinkSessionSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=32, max_length=256)
    jira_base_url: str
    pat: SecretStr = Field(min_length=8)


def _link_key(token: str) -> str:
    digest = hashlib.sha256(token.encode()).hexdigest()
    return f"jira-link-session:{digest}"


async def _redis(settings: Settings) -> Redis:
    return Redis.from_url(settings.redis_url, decode_responses=True)


@router.post("/link-session", response_model=JiraLinkSessionResponse)
async def create_link_session(
    payload: ApprovalActionRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> JiraLinkSessionResponse:
    token = secrets.token_urlsafe(32)
    redis = await _redis(settings)
    try:
        created = await redis.set(
            _link_key(token),
            json.dumps({"actor": payload.actor.model_dump(), "teams": payload.teams.model_dump()}),
            ex=settings.jira_link_session_ttl_seconds,
            nx=True,
        )
        if not created:
            raise HTTPException(status_code=503, detail="Could not create a link session")
    finally:
        await redis.aclose()
    base = settings.public_base_url.rstrip("/")
    return JiraLinkSessionResponse(
        url=f"{base}/jira/link#token={token}",
        expires_in_seconds=settings.jira_link_session_ttl_seconds,
    )


@public_router.get("/jira/link", response_class=HTMLResponse)
async def link_page() -> HTMLResponse:
    template = Path(__file__).with_name("jira_link.html").read_text(encoding="utf-8")
    content_security_policy = (
        "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "connect-src 'self'; form-action 'self'; frame-ancestors 'none'"
    )
    return HTMLResponse(
        template,
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": content_security_policy,
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


@public_router.post("/jira/link-session")
async def submit_link_session(
    payload: JiraLinkSessionSubmit,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str | None]:
    redis = await _redis(settings)
    key = _link_key(payload.token)
    lock_key = f"{key}:lock"
    lock_acquired = False
    try:
        lock_acquired = bool(await redis.set(lock_key, "1", ex=60, nx=True))
        if not lock_acquired:
            raise HTTPException(status_code=409, detail="This link session is already in use")
        raw = await redis.get(key)
        if raw is None:
            raise HTTPException(status_code=410, detail="This link session expired or was used")
        context: dict[str, Any] = json.loads(raw)
        actor = UserIdentity.model_validate(context["actor"])
        try:
            user_id, username, email = await link_jira_identity(
                session,
                settings,
                actor,
                payload.jira_base_url,
                payload.pat.get_secret_value(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except JiraError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except VaultError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        await redis.delete(key)
        return {
            "status": "linked",
            "user_id": str(user_id),
            "jira_username": username,
            "jira_email": email,
        }
    finally:
        if lock_acquired:
            await redis.delete(lock_key)
        await redis.aclose()


@router.post("/link", status_code=status.HTTP_201_CREATED)
async def link(
    payload: JiraLinkRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, str | None]:
    try:
        user_id, username, email = await link_jira_identity(
            session,
            settings,
            payload.actor,
            payload.jira_base_url,
            payload.pat.get_secret_value(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except JiraError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {
        "status": "linked",
        "user_id": str(user_id),
        "jira_username": username,
        "jira_email": email,
    }


@router.get("/status")
async def jira_status(
    aad_object_id: Annotated[str, Query(min_length=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str | None]:
    identity = await get_jira_identity_status(session, aad_object_id)
    if identity is None:
        return {"status": "not_linked", "jira_username": None, "jira_email": None}
    return {
        "status": identity.status.value,
        "jira_username": identity.jira_username,
        "jira_email": identity.jira_email,
    }


@router.delete("/link", status_code=status.HTTP_204_NO_CONTENT)
async def unlink(
    aad_object_id: Annotated[str, Query(min_length=1)],
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    try:
        removed = await unlink_jira_identity(session, settings, aad_object_id)
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=404, detail="Jira identity is not linked")
