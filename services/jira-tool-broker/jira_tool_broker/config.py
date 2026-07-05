from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://agent_platform:change-me@localhost/agent_platform"
    vault_addr: str = "http://localhost:8200"
    vault_token: SecretStr = SecretStr("dev-only")
    vault_mount: str = "secret"
    jira_timeout_seconds: float = 10.0
    broker_internal_token: SecretStr = SecretStr("change-me")


@lru_cache
def get_settings() -> Settings:
    return Settings()
