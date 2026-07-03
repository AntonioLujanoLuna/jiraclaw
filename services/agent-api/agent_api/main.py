import logging
import secrets
import uuid

from agent_schemas import AgentMessageRequest, AgentMessageResponse
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings
from .logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title="Agent API", version="0.1.0")
bearer = HTTPBearer(auto_error=False)


def require_internal_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> None:
    expected = settings.agent_api_internal_token.get_secret_value()
    if credentials is None or not secrets.compare_digest(credentials.credentials, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid service token"
        )


@app.middleware("http")
async def request_context(request: Request, call_next):  # type: ignore[no-untyped-def]
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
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
async def messages(payload: AgentMessageRequest, request: Request) -> AgentMessageResponse:
    # The runtime adapter lands in AGENT-009. Until then this endpoint safely proves bot/API wiring.
    logger.info("message accepted", extra={"request_id": request.headers.get("x-request-id")})
    return AgentMessageResponse(
        text="Agent runtime is not configured yet; your message was accepted safely.",
        request_id=request.headers.get("x-request-id"),
    )
