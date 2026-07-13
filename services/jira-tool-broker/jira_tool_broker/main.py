from typing import Annotated

from agent_schemas import ToolCallRequest, ToolCallResponse
from fastapi import Depends, FastAPI, HTTPException
from platform_core import JiraError, VaultError
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from .auth import require_internal_token
from .config import Settings, get_settings
from .db import get_session
from .service import execute_read_tool, execute_write_tool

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
        if tool_name in {
            "jira.create_issue",
            "jira.add_comment",
            "jira.transition_issue",
            "jira.update_issue",
            "jira.assign_issue",
            "jira.delete_issue",
        }:
            return await execute_write_tool(tool_name, request, session, settings)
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
    "/tools/jira.list_projects",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def list_projects(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.list_projects", request, session, settings)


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


@app.post(
    "/tools/jira.get_comments",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def get_comments(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.get_comments", request, session, settings)


@app.post(
    "/tools/jira.get_worklogs",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def get_worklogs(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.get_worklogs", request, session, settings)


@app.post(
    "/tools/jira.create_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def create_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.create_issue", request, session, settings)


@app.post(
    "/tools/jira.add_comment",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def add_comment(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.add_comment", request, session, settings)


@app.post(
    "/tools/jira.transition_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def transition_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.transition_issue", request, session, settings)


@app.post(
    "/tools/jira.update_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def update_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.update_issue", request, session, settings)


@app.post(
    "/tools/jira.assign_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def assign_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.assign_issue", request, session, settings)


@app.post(
    "/tools/jira.delete_issue",
    response_model=ToolCallResponse,
    dependencies=[Depends(require_internal_token)],
)
async def delete_issue(
    request: ToolCallRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToolCallResponse:
    return await run_tool("jira.delete_issue", request, session, settings)
