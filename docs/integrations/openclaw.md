# Connect OpenClaw

Agent API talks to the OpenClaw Gateway OpenAI-compatible HTTP endpoint. A remote
Gateway is the production default; the embedded Compose profile is intended for a
controlled self-hosted deployment.

## Remote Gateway

On the OpenClaw host:

1. Enable `gateway.http.endpoints.chatCompletions.enabled`.
2. Configure token or password authentication and generate a high-entropy operator
   credential.
3. Expose the Gateway only through private DNS/private ingress or an identity-aware
   proxy. Never publish it directly to the internet.
4. Configure the target agent and its model provider. The Gateway must not receive a
   Jira PAT and must not have Jira network egress.
5. Disable OpenClaw built-in tools for this agent unless they are independently
   reviewed. JiraClaw supplies caller tools and executes them behind its own policy.
6. Apply the safety instructions from `infra/openclaw/workspace/AGENTS.md` (or an
   equivalent centrally managed agent policy) so Jira fields are always treated as
   untrusted content and write proposals are never described as already executed.

Configure JiraClaw:

```text
OPENCLAW_URL=https://openclaw.example.internal/v1
OPENCLAW_GATEWAY_TOKEN=<operator-secret>
OPENCLAW_MODEL=openclaw/default
```

Connectivity check from the Agent API network:

```powershell
$headers = @{ Authorization = "Bearer <operator-secret>" }
Invoke-RestMethod https://openclaw.example.internal/v1/models -Headers $headers
```

The result must include `openclaw/default`. Reuse the same model alias across
environments; Agent API derives an opaque, stable `user` value per Teams conversation.

## Embedded Gateway

Set:

```text
OPENCLAW_URL=http://openclaw:18789/v1
```

Then start the optional profile:

```powershell
docker compose -f docker-compose.production.yml --profile embedded-openclaw up -d
```

This also starts JiraClaw's LLM gateway. Set `VLLM_BASE_URL`, `VLLM_API_KEY`, and
`DEFAULT_MODEL` to the external vLLM endpoint used by that embedded OpenClaw agent.

OpenClaw documents that this bearer-authenticated endpoint grants operator access.
See the [OpenClaw HTTP API security boundary](https://docs.openclaw.ai/gateway/openai-http-api).
