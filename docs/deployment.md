# Production deployment

`docker-compose.production.yml` runs only JiraClaw application services. PostgreSQL,
Redis, Jira Data Center, Vault, and vLLM are external dependencies. Only the Teams bot
is bound to the host, on loopback, for an authenticated TLS reverse proxy.

## Configure

1. Copy `.env.production.example` to `.env.production` and replace every placeholder.
2. Set `DATABASE_URL` and `REDIS_URL` to managed TLS endpoints.
3. Set `JIRA_ALLOWED_HOSTS` to exact Jira Data Center hostnames. Keep
   `JIRA_ALLOW_HTTP=false`.
4. Set `VAULT_ADDR` to enterprise Vault and replace the bootstrap token with workload
   identity/AppRole injection in the target platform.
5. Set `VLLM_BASE_URL`, `VLLM_API_KEY`, and `DEFAULT_MODEL` to the deployed
   OpenAI-compatible vLLM service.
6. Install the internal CA bundle in the application images when Jira, Vault, Redis,
   PostgreSQL, or vLLM use a private PKI. Do not disable TLS verification.

Validate without starting services:

```powershell
$env:ENV_FILE = ".env.production.example"
docker compose -f docker-compose.production.yml config --quiet
```

Build and start:

```powershell
docker compose -f docker-compose.production.yml build
docker compose -f docker-compose.production.yml up -d
```

## Network and secrets

- Publish `https://<public-host>/api/messages` through a TLS reverse proxy to
  `127.0.0.1:3978/api/messages`.
- Do not expose Agent API, Jira broker, LLM gateway, OpenClaw, PostgreSQL, Redis, or
  Vault ports.
- Permit Jira egress only from `jira-tool-broker`; permit vLLM egress only from
  `llm-gateway`. Compose's internal network is a baseline, not a substitute for host or
  Kubernetes egress policy.
- Treat the OpenClaw token and internal service tokens as operator credentials. Inject
  them from the deployment secret manager rather than committing `.env.production`.
- Back up PostgreSQL and monitor approval failures, repeated 409 responses, tool-call
  loops, and service 5xx rates.

For Kubernetes/OpenShift, preserve the same service graph and enforce it with
NetworkPolicy. Run Alembic as a pre-deployment job before rolling Agent API replicas.
