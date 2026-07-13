import logging
import uuid

from agent_schemas import AgentMessageRequest, AgentMessageResponse, ApprovalCard
from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from .approval_routes import router as approval_router
from .config import get_settings
from .db import get_session
from .jira_routes import public_router as jira_public_router
from .jira_routes import router as jira_router
from .logging import configure_logging
from .main_auth import require_internal_token
from .orchestrator import (
    AgentRuntimeError,
    ApprovalPending,
    JiraLinkRequired,
    OpenClawRuntime,
    ensure_user_and_session,
)
from .watch_routes import router as watch_router
from .watch_routes import runner_router as watch_runner_router

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title="Agent API", version="0.1.0")
app.include_router(jira_router)
app.include_router(jira_public_router)
app.include_router(approval_router)
app.include_router(watch_router)
app.include_router(watch_runner_router)


@app.middleware("http")
async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "agent-api"}


@app.post(
    "/api/messages",
    response_model=AgentMessageResponse,
    tags=["messages"],
    dependencies=[Depends(require_internal_token)],
)
async def messages(
    payload: AgentMessageRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> AgentMessageResponse:
    request_id = request.state.request_id
    logger.info("message accepted", extra={"request_id": request_id})
    user_id = await ensure_user_and_session(session, payload)
    runtime = OpenClawRuntime(settings)
    try:
        text = await runtime.run(
            user_id=user_id, payload=payload, request_id=request_id, session=session
        )
    except ApprovalPending as exc:
        return AgentMessageResponse(
            text="I prepared the Jira action and need your explicit approval.",
            approval_card=ApprovalCard(
                approval_id=exc.approval_id,
                summary=exc.summary,
                expires_at=exc.expires_at,
                risk_level=exc.risk_level,
            ),
            request_id=request_id,
        )
    except JiraLinkRequired:
        text = "Necesitas vincular tu cuenta de Jira antes de consultar issues."
    except AgentRuntimeError as exc:
        logger.warning("agent runtime failed", extra={"request_id": request_id})
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return AgentMessageResponse(text=text, request_id=request_id)
