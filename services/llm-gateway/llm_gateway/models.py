from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="allow")
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    model: str
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    tools: list[dict[str, Any]] | None = Field(default=None, max_length=20)
    tool_choice: str | dict[str, Any] | None = None
    temperature: float = Field(default=0.1, ge=0, le=1)
    top_p: float | None = Field(default=None, ge=0, le=1)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    stop: str | list[str] | None = None
    seed: int | None = None
    stream_options: dict[str, Any] | None = None
    max_tokens: int = Field(default=1_024, ge=1)
    stream: bool = False
    parallel_tool_calls: bool = False

    @model_validator(mode="after")
    def validate_parallel_tools(self) -> "ChatCompletionRequest":
        if self.parallel_tool_calls:
            raise ValueError("Parallel tool calls are disabled")
        return self
