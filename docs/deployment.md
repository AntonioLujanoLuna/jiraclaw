# Production deployment

`docker-compose.production.yml` runs JiraClaw against external PostgreSQL, Redis, Jira
Data Center, Vault, and OpenClaw. Teams bot and the public Jira linking page bind only
to host loopback for a TLS reverse proxy. The optional `embedded-openclaw` profile also
starts OpenClaw and the LLM gateway, pointing them at external vLLM.

For a single-host pilot, `docker-compose.self-hosted.yml` instead adds persistent
PostgreSQL, authenticated Redis, and a single-node Vault using integrated Raft storage.
It is not a high-availability or auto-unseal Vault design, but it is intentionally not
the disposable Vault development server used by local development.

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

## Self-hosted infrastructure (single-host pilot)

This mode keeps PostgreSQL, Redis, and Vault on the internal Compose network; it does
not publish their ports. Jira, vLLM, Azure Bot Service, and the public HTTPS endpoint
remain external requirements.

1. Copy `.env.self-hosted.example` to `.env.self-hosted`. Replace every placeholder
   and keep the PostgreSQL and Redis passwords consistent with their URLs. Put the
   future Vault token in `./secrets/vault-token`, not in the env file.
2. Start the infrastructure only. Vault starts sealed by design:

```powershell
Copy-Item .env.self-hosted.example .env.self-hosted
$env:ENV_FILE = ".env.self-hosted"
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml up -d postgres redis vault
```

3. Initialize Vault once. Store the recovery key and initial root token in the
   organization-approved offline secret escrow; do not save the command output in this
   repository, shell history, or the Compose env file. Then unseal Vault after each
   container/host restart (or add a platform-approved auto-unseal mechanism).

```powershell
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault operator init -key-shares=3 -key-threshold=2
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault operator unseal <unseal-key-1>
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault operator unseal <unseal-key-2>
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault login <initial-root-token>
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault secrets enable -path=secret kv-v2
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault policy write jiraclaw /vault/config/jiraclaw-policy.hcl
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml exec vault vault token create -orphan -policy=jiraclaw
```

Write only the token from the last command to `./secrets/vault-token` with no trailing
whitespace. Restrict the file to the deployment account. The application mounts it
read-only and can access only `secret/users/*`.

4. Validate the merged configuration and start the application with embedded OpenClaw:

```powershell
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml --profile embedded-openclaw config --quiet
docker compose --env-file .env.self-hosted -f docker-compose.production.yml -f docker-compose.self-hosted.yml --profile embedded-openclaw up -d --build
```

Back up the `postgres-data` volume and take regular encrypted Vault Raft snapshots. A
single Docker host is a pilot deployment; use managed or clustered infrastructure for
availability requirements.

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
the [corporate Jira rollout checklist](real-jira-rollout.md),
[OpenClaw](integrations/openclaw.md), and the [pilot runbook](runbook.md).
