# JiraClaw

Secure foundation for a multi-user Microsoft Teams agent backed by Jira Data Center. Teams supplies the user identity, the Agent API owns authorization and approvals, and a dedicated broker is the only component allowed to reach Jira with a user's token.

This first implementation covers the platform foundation (AGENT-001 through AGENT-003):

- FastAPI services for `agent-api`, `jira-tool-broker`, and `llm-gateway`.
- TypeScript/Bot Framework service for `teams-bot`.
- Shared strict Pydantic contracts.
- PostgreSQL models and an Alembic migration for users, Jira identities, sessions, approvals, audit events, and Teams conversation references.
- Redis and PostgreSQL in Docker Compose.
- Service-token protection on the Agent API message endpoint.
- Health checks, structured logging, tests, linting, and complete Dockerfiles.

Business integrations are intentionally not simulated: Jira PAT storage, OpenClaw, vLLM proxying, Entra SSO validation, and approval execution require the next tickets and real environment configuration.

## Prerequisites

- Docker Desktop with Compose, or Python 3.12+ and Node.js 22.13+ for host-side tests.
- A copy of `.env.example` named `.env`.

## Run locally

PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

The local development ports are:

| Service | URL |
| --- | --- |
| Agent API | http://localhost:8000/docs |
| Jira Tool Broker | http://localhost:8001/docs |
| LLM Gateway | http://localhost:8002/docs |
| Teams Bot | http://localhost:3978/health |

Only a reverse proxy should be public in production. The development port mappings are for local diagnostics.

## Test and lint

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check .

Set-Location services/teams-bot
npm install
npm test
npm run lint
npm run build
```

With GNU Make, the equivalent entry points are `make dev`, `make test`, `make lint`, and `make migrate`.

## Database migrations

The Agent API container applies migrations before starting. To apply them manually:

```powershell
docker compose run --rm agent-api alembic upgrade head
```

## Security boundaries

- Jira credentials must be stored in a secrets manager; PostgreSQL stores only `secret_ref`.
- PATs must never be passed to the model or written to logs.
- OpenClaw must not have network access to Jira.
- Writes are represented by policy as approval-required; unknown and destructive tools are denied.
- `AGENT_API_INTERNAL_TOKEN` is a development app-to-app credential and must be rotated in every deployed environment.

See [architecture](docs/architecture.md), [security notes](docs/security.md), and [local development](docs/local-dev.md).

## Next implementation slice

1. AGENT-004: resilient asynchronous Jira Data Center client with PAT redaction and mocked tests.
2. AGENT-005: Jira identity linking backed by Vault or the selected enterprise secrets manager.
3. AGENT-006: read-only Jira tools with audit events and limits.
4. AGENT-007/008: complete Teams identity extraction and message orchestration.
