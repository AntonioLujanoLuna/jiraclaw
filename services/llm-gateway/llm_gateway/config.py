from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    vllm_base_url: str = "http://localhost:8081/v1"
    vllm_api_key: SecretStr = SecretStr("local")
    default_model: str = "Qwen/Qwen3.5-32B-Instruct"
    llm_gateway_internal_token: SecretStr = SecretStr("change-me")
    redis_url: str = "redis://localhost:6379/0"
    llm_timeout_seconds: float = 60.0
    llm_max_input_chars: int = 120_000
    llm_max_output_tokens: int = 4_096
    llm_requests_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
