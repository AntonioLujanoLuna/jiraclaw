from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    public_base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+asyncpg://agent_platform:change-me@localhost/agent_platform"
    redis_url: str = "redis://localhost:6379/0"
    agent_api_internal_token: SecretStr = SecretStr("change-me")
    jira_allowed_hosts: str = "jira.example.internal"
    jira_allow_http: bool = False
    jira_timeout_seconds: float = 10.0
    vault_addr: str = "http://localhost:8200"
    vault_token: SecretStr = SecretStr("dev-only")
    vault_token_file: str | None = None
    vault_mount: str = "secret"
    openclaw_url: str = "http://localhost:18789/v1"
    openclaw_gateway_token: SecretStr = SecretStr("change-me-openclaw")
    openclaw_model: str = "openclaw/default"
    jira_broker_url: str = "http://localhost:8001"
    broker_internal_token: SecretStr = SecretStr("change-me")
    llm_max_tool_calls: int = 4
    agent_timeout_seconds: float = 60.0
    approval_ttl_seconds: int = 600
    jira_link_session_ttl_seconds: int = 600
    teams_bot_url: str = "http://teams-bot:3978"
    watch_runner_token: SecretStr = SecretStr("change-me-watch-runner")

    @property
    def jira_hosts(self) -> list[str]:
        return [host.strip() for host in self.jira_allowed_hosts.split(",") if host.strip()]

    def vault_auth_token(self) -> str:
        if self.vault_token_file:
            return Path(self.vault_token_file).read_text(encoding="utf-8").strip()
        return self.vault_token.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
