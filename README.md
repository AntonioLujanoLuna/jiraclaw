# JiraClaw

Secure foundation for a multi-user Microsoft Teams agent backed by Jira Data Center. Teams supplies the user identity, the Agent API owns authorization and approvals, and a dedicated broker is the only component allowed to reach Jira with a user's token.

The current implementation covers the platform foundation, Jira read-only tools, and
the complete local conversational path through OpenClaw:

- FastAPI services for `agent-api`, `jira-tool-broker`, and `llm-gateway`.
- TypeScript/Bot Framework service for `teams-bot`.
- Shared strict Pydantic contracts.
- PostgreSQL models and an Alembic migration for users, Jira identities, sessions, approvals, audit events, and Teams conversation references.
- Redis and PostgreSQL in Docker Compose.
- Service-token protection on the Agent API message endpoint.
- Jira Data Center PAT validation and identity link/status/unlink endpoints.
- Vault KV v2 storage: PostgreSQL contains only an opaque secret reference.
- Read-only Jira broker tools for project listing, search, issue details, transitions,
  comments, and worklogs.
- Approval-backed Jira writes for issue creation, controlled field updates, assignment,
  comments, and transitions.
- Explicit destructive approval for a single-issue deletion; bulk, administrative, and
  arbitrary REST operations remain unavailable.
- Expiring, actor- and conversation-bound approvals that are claimed atomically and
  cannot be reused.
- Teams Adaptive Cards with Approve and Reject actions.
- Append-only audit events with argument hashes and redacted argument summaries.
- A development-only Jira fake and Vault dev server for repeatable local testing.
- OpenClaw as the agent runtime, with stable opaque conversation sessions and
  caller-executed Jira tools.
- An authenticated, rate-limited OpenAI-compatible gateway between OpenClaw and vLLM.
- A development-only vLLM fake that exercises streaming tool calls without a GPU.
- Health checks, structured logging, tests, linting, and complete Dockerfiles.

The Jira and vLLM fakes and Vault dev mode are local fixtures only. Production requires
Azure Bot registration, exact tenant configuration, private infrastructure endpoints,
TLS, and deployment-managed secrets as described in the integration guides.

For a single-host pilot, the production deployment can also run PostgreSQL, Redis, and
non-development Vault in Compose. See the self-hosted infrastructure section in the
[production deployment guide](docs/deployment.md).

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
| OpenClaw Gateway | http://localhost:18789/healthz |
| Teams Bot | http://localhost:3978/health |
| Jira fake (development only) | http://localhost:8080/docs |
| vLLM fake (development only) | http://localhost:8081/health |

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

To exercise PAT linking, Vault resolution, reads, and an approved Jira write executed
exactly once through the full Agent API -> OpenClaw -> LLM Gateway -> vLLM loop:

```powershell
./scripts/smoke-test.ps1
```

## Database migrations

The Agent API container applies migrations before starting. To apply them manually:

```powershell
docker compose run --rm agent-api alembic upgrade head
```

## Security boundaries

- Jira credentials must be stored in a secrets manager; PostgreSQL stores only `secret_ref`.
- PATs must never be passed to the model or written to logs.
- OpenClaw has no Jira credential and does not call Jira directly; client-side tool
  calls return to the Agent API and its policy boundary.
- The OpenClaw Gateway bearer token grants operator-level access. Keep the endpoint on
  a private network and never expose the development port mapping in production.
- Writes are represented by policy as approval-required; unknown and destructive tools are denied.
- `AGENT_API_INTERNAL_TOKEN` is a development app-to-app credential and must be rotated in every deployed environment.

See [architecture](docs/architecture.md), [security notes](docs/security.md), and
[local development](docs/local-dev.md). For a real environment, follow the
[production deployment guide](docs/deployment.md), [Teams setup](docs/integrations/teams.md),
[Jira Data Center setup](docs/integrations/jira-data-center.md),
[corporate Jira rollout checklist](docs/real-jira-rollout.md),
[weekly Jira watches](docs/watches.md),
[OpenClaw setup](docs/integrations/openclaw.md), and [pilot runbook](docs/runbook.md).

## Next implementation slice

1. Add production network policy, workload identity/mTLS, observability, and secret rotation.
2. Validate against the deployed Jira Data Center, OpenClaw, and Teams tenant.
3. Add optional Teams SSO if Graph-derived attributes or permissions are required.
4. Add proactive Teams updates and broader Jira field mapping after pilot feedback.
