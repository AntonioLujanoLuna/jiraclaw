import json
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse

app = FastAPI(title="Development vLLM Fake", version="0.1.0")
api_key = os.getenv("VLLM_API_KEY", "local")
model = os.getenv("DEFAULT_MODEL", "Qwen/Qwen3.5-32B-Instruct")


def authenticate(authorization: str | None) -> None:
    if authorization != f"Bearer {api_key}":
        raise HTTPException(status_code=401, detail="Invalid API key")


def completion(message: dict[str, Any], *, finish_reason: str) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
    }


def streaming_completion(message: dict[str, Any], *, finish_reason: str) -> StreamingResponse:
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"

    def event(payload: dict[str, Any]) -> str:
        envelope = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            **payload,
        }
        return f"data: {json.dumps(envelope)}\n\n"

    async def body():  # type: ignore[no-untyped-def]
        yield event(
            {"choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]}
        )
        if message.get("tool_calls"):
            tool_call = message["tool_calls"][0]
            yield event(
                {
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"tool_calls": [{"index": 0, **tool_call}]},
                            "finish_reason": None,
                        }
                    ]
                }
            )
        else:
            yield event(
                {
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"content": message.get("content", "")},
                            "finish_reason": None,
                        }
                    ]
                }
            )
        yield event({"choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]})
        yield event(
            {
                "choices": [],
                "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            }
        )
        yield "data: [DONE]\n\n"

    return StreamingResponse(body(), media_type="text/event-stream")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
async def models(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    authenticate(authorization)
    return {"object": "list", "data": [{"id": model, "object": "model"}]}


@app.post("/v1/chat/completions")
async def chat(payload: dict[str, Any], authorization: str | None = Header(default=None)) -> Any:
    authenticate(authorization)
    messages = payload.get("messages", [])
    if not messages:
        raise HTTPException(status_code=400, detail="messages are required")
    user_text = next(
        (str(item.get("content", "")) for item in reversed(messages) if item.get("role") == "user"),
        "",
    )
    tool_data: dict[str, Any] | None = None
    for line in reversed(user_text.splitlines()):
        if line.startswith("Tool:"):
            try:
                parsed = json.loads(line.split(":", 2)[2].strip())
                if isinstance(parsed, dict):
                    tool_data = parsed
            except (IndexError, json.JSONDecodeError):
                pass
            break
    latest_final_assistant_index = max(
        (
            index
            for index, item in enumerate(messages)
            if item.get("role") == "assistant" and not item.get("tool_calls")
        ),
        default=-1,
    )
    tool_message = next(
        (
            item
            for index, item in reversed(list(enumerate(messages)))
            if item.get("role") == "tool" and index > latest_final_assistant_index
        ),
        None,
    )
    if tool_data is None and tool_message is not None:
        parsed = json.loads(tool_message.get("content") or "{}")
        delegated = isinstance(parsed, dict) and (
            parsed.get("message") == "Tool execution delegated to client"
        )
        if isinstance(parsed, dict) and not delegated:
            tool_data = parsed
    if tool_data is not None:
        if "issues" in tool_data:
            issues = tool_data.get("issues", [])
            keys = ", ".join(item.get("key", "") for item in issues)
            text = f"Encontrados {len(issues)} issue(s): {keys}."
        elif "transitions" in tool_data:
            names = ", ".join(item.get("name", "") for item in tool_data["transitions"])
            text = f"Las transiciones disponibles son: {names}."
        elif "target_status" in tool_data:
            text = (
                f"El issue {tool_data.get('issue_key', '')} se movió a "
                f"{tool_data.get('target_status', '')}."
            )
        elif "comment" in tool_data and "issue_key" in tool_data:
            text = f"Se añadió el comentario a {tool_data['issue_key']}."
        else:
            issue_key = tool_data.get("key", "")
            summary = tool_data.get("fields", {}).get("summary", "")
            text = f"El issue {issue_key}: {summary}."
        message = {"role": "assistant", "content": text}
        if payload.get("stream"):
            return streaming_completion(message, finish_reason="stop")
        return completion(message, finish_reason="stop")

    lowered = user_text.casefold()
    if any(word in lowered for word in ("crea", "create")):
        name = "jira_create_issue"
        arguments = {
            "project_key": "DEMO",
            "summary": "Demo issue created from Teams",
            "description": "Created by the JiraClaw end-to-end test.",
            "issue_type": "Bug",
        }
    elif any(word in lowered for word in ("coment", "comment")):
        name = "jira_add_comment"
        arguments = {"issue_key": "DEMO-1", "comment": "Approved comment from Teams."}
    elif any(word in lowered for word in ("mueve", "move", "transition to")):
        name = "jira_transition_issue"
        arguments = {
            "issue_key": "DEMO-1",
            "target_status": "Done",
            "reason": "Explicitly requested from Teams.",
        }
    elif "transicion" in lowered:
        name = "jira_get_transitions"
        arguments = {"issue_key": "DEMO-1"}
    elif "demo-1" in lowered or "resume" in lowered:
        name = "jira_get_issue"
        arguments = {"issue_key": "DEMO-1"}
    else:
        name = "jira_search_issues"
        arguments = {"jql": "project = DEMO", "max_results": 10}
    tool_call = {
        "id": f"call-{uuid.uuid4().hex}",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }
    message = {"role": "assistant", "content": None, "tool_calls": [tool_call]}
    if payload.get("stream"):
        return streaming_completion(message, finish_reason="tool_calls")
    return completion(message, finish_reason="tool_calls")
