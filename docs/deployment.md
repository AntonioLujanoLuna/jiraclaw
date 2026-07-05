# Production deployment

`docker-compose.production.yml` runs JiraClaw against external PostgreSQL, Redis, Jira
Data Center, Vault, and OpenClaw. Teams bot and the public Jira linking page bind only
to host loopback for a TLS reverse proxy. The optional `embedded-openclaw` profile also
starts OpenClaw and the LLM gateway, pointing them at external vLLM.

## Configure

1. Copy `.env.production.example` to `.env.production` and replace every placeholder.
2. Set `DATABASE_URL` and `REDIS_URL` to managed TLS endpoints.
3. Set `JIRA_ALLOWED_HOSTS` to exact Jira Data Center hostnames. Keep
   `JIRA_ALLOW_HTTP=false`.
4. Set `VAULT_ADDR` to enterprise Vault and replace the bootstrap token with workload
   identity/AppRole injection in the target platform.
5. Set `OPENCLAW_URL`, `OPENCLAW_GATEWAY_TOKEN`, and `OPENCLAW_MODEL` for the private
   remote Gateway. For the embedded profile, also set `VLLM_BASE_URL`, `VLLM_API_KEY`,
   and `DEFAULT_MODEL`.
6. Install the internal CA bundle in the application images when Jira, Vault, Redis,
   PostgreSQL, or vLLM use a private PKI. Do not disable TLS verification.

Validate without starting services:

```powershell
$env:ENV_FILE = ".env.production.example"
docker compose -f docker-compose.production.yml config --quiet
```

Build and start with remote OpenClaw:

```powershell
docker compose -f docker-compose.production.yml build
docker compose -f docker-compose.production.yml up -d
```

For embedded OpenClaw:

```powershell
docker compose -f docker-compose.production.yml --profile embedded-openclaw up -d
```

Configure the host reverse proxy from `infra/nginx/jiraclaw.conf.template`: replace
`{{PUBLIC_HOST}}`, install the TLS certificate/key, and route only `/api/messages` to
the bot and `/jira/` to Agent API. Serve organization-approved privacy and terms pages
referenced by the Teams manifest.

## Network and secrets

- Publish `https://<public-host>/api/messages` to `127.0.0.1:3978/api/messages` and
  `https://<public-host>/jira/` to `127.0.0.1:8000/jira/` through TLS.
- Do not expose Agent API, Jira broker, LLM gateway, OpenClaw, PostgreSQL, Redis, or
  Vault ports.
- Permit Jira egress only from `jira-tool-broker`; permit vLLM egress only from
  `llm-gateway`. Compose's internal network is a baseline, not a substitute for host or
  Kubernetes egress policy.
- Treat the OpenClaw token and internal service tokens as operator credentials. Inject
  them from the deployment secret manager rather than committing `.env.production`.
- Prefer a Vault Agent-rendered short-lived token file through `VAULT_TOKEN_FILE` over
  a static `VAULT_TOKEN`. The file must be mounted read-only into Agent API and broker.
- Back up PostgreSQL and monitor approval failures, repeated 409 responses, tool-call
  loops, and service 5xx rates.

For Kubernetes/OpenShift, preserve the same service graph and enforce it with
NetworkPolicy. Run Alembic as a pre-deployment job before rolling Agent API replicas.

Continue with [Teams](integrations/teams.md), [Jira Data Center](integrations/jira-data-center.md),
[OpenClaw](integrations/openclaw.md), and the [pilot runbook](runbook.md).
