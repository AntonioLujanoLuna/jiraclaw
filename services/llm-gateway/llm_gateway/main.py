import json
import time
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from redis.asyncio import Redis

from .auth import require_internal_token
from .config import Settings, get_settings
from .models import ChatCompletionRequest

app = FastAPI(title="LLM Gateway", version="0.1.0")


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "llm-gateway"}


async def enforce_rate_limit(settings: Settings, user_id: str) -> None:
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    window = int(time.time() // 60)
    key = f"llm-rate:{user_id}:{window}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 70)
    finally:
        await redis.aclose()
    if count > settings.llm_requests_per_minute:
        raise HTTPException(status_code=429, detail="LLM rate limit exceeded")


@app.post(
    "/v1/chat/completions",
    dependencies=[Depends(require_internal_token)],
    response_class=JSONResponse,
)
async def chat_completions(
    payload: ChatCompletionRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    x_actor_user_id: Annotated[str, Header(min_length=1)] = "openclaw",
) -> Any:
    if payload.model != settings.default_model:
        raise HTTPException(status_code=403, detail="Model is not allowlisted")
    if payload.max_tokens > settings.llm_max_output_tokens:
        raise HTTPException(status_code=400, detail="Requested output is too large")
    serialized = payload.model_dump(exclude_none=True)
    if len(json.dumps(serialized, separators=(",", ":"))) > settings.llm_max_input_chars:
        raise HTTPException(status_code=413, detail="LLM input is too large")
    await enforce_rate_limit(settings, x_actor_user_id)

    headers = {
        "Authorization": f"Bearer {settings.vllm_api_key.get_secret_value()}",
        "Content-Type": "application/json",
        "x-request-id": request.headers.get("x-request-id", ""),
    }
    client = httpx.AsyncClient(
        base_url=settings.vllm_base_url.rstrip("/"),
        timeout=httpx.Timeout(settings.llm_timeout_seconds),
    )
    try:
        upstream_request = client.build_request(
            "POST", "/chat/completions", headers=headers, json=serialized
        )
        response = await client.send(upstream_request, stream=payload.stream)
    except (httpx.ConnectError, httpx.TimeoutException) as exc:
        await client.aclose()
        raise HTTPException(status_code=503, detail="vLLM is unavailable") from exc
    if response.is_error:
        await response.aread()
        await response.aclose()
        await client.aclose()
        raise HTTPException(status_code=502, detail="vLLM rejected the request")
    if payload.stream:

        async def stream_body():  # type: ignore[no-untyped-def]
            try:
                async for chunk in response.aiter_raw():
                    yield chunk
            finally:
                await response.aclose()
                await client.aclose()

        return StreamingResponse(stream_body(), media_type="text/event-stream")
    try:
        data = response.json()
    except ValueError as exc:
        await response.aclose()
        await client.aclose()
        raise HTTPException(status_code=502, detail="vLLM returned invalid JSON") from exc
    await response.aclose()
    await client.aclose()
    return data


@app.get("/v1/models", dependencies=[Depends(require_internal_token)])
async def models(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, Any]:
    return {
        "object": "list",
        "data": [{"id": settings.default_model, "object": "model", "owned_by": "internal"}],
    }
