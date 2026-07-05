from typing import Annotated

from agent_schemas import ToolCallRequest, ToolCallResponse
from fastapi import Depends, FastAPI, HTTPException
from platform_core import JiraError, VaultError
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import require_internal_token
from .config import Settings, get_settings
from .db import get_session
from .service import execute_read_tool

app = FastAPI(title="Jira Tool Broker", version="0.1.0")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "jira-tool-broker"}


async def run_tool(
    tool_name: str,
    request: ToolCallRequest,
    session: AsyncSession,
    settings: Settings,
) -> ToolCallResponse:
    try:
        return await execute_read_tool(tool_name, request, session, settings)
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except JiraError as exc:
        code = 404 if exc.status_code == 404 else 502
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except VaultError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post(
    "/tools/jira.search_issues",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def search_issues(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.search_issues", request, session, settings)


@app.post(
    "/tools/jira.get_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def get_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.get_issue", request, session, settings)


@app.post(
    "/tools/jira.get_transitions",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def get_transitions(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.get_transitions", request, session, settings)
