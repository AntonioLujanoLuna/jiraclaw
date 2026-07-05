from typing import Annotated

from agent_schemas import UserIdentity
from fastapi import APIRouter, Depends, HTTPException, Query, status
from platform_core import JiraError, VaultError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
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


class JiraLinkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: UserIdentity
    jira_base_url: str
    pat: SecretStr = Field(min_length=8)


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
