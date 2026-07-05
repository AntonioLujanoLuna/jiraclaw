import pytest
from llm_gateway.models import ChatCompletionRequest
from pydantic import ValidationError


def test_gateway_allows_streaming_but_rejects_parallel_tools() -> None:
    request = ChatCompletionRequest(
        model="model", messages=[{"role": "user", "content": "hi"}], stream=True
    )
    assert request.stream
    with pytest.raises(ValidationError, match="Parallel"):
        ChatCompletionRequest(
            model="model",
            messages=[{"role": "user", "content": "hi"}],
            parallel_tool_calls=True,
        )


def test_gateway_preserves_provider_compatibility_fields() -> None:
    request = ChatCompletionRequest.model_validate(
        {"model": "model", "messages": [{"role": "user", "content": "hi"}], "user": "x"}
    )
    assert request.model_dump()["user"] == "x"
