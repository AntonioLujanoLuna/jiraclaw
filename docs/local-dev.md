# Local development

Copy `.env.example` to `.env` and change the database and internal service passwords.
Docker Compose starts PostgreSQL, Redis, Vault dev, Jira and vLLM fakes, OpenClaw, and
the four application services.

Vault dev, Jira fake, and vLLM fake are disposable local fixtures. Never deploy them as
production dependencies. Configure `JIRA_ALLOWED_HOSTS`, disable `JIRA_ALLOW_HTTP`,
point `VAULT_ADDR` at enterprise Vault, and point `VLLM_BASE_URL` at the deployed vLLM
API when connecting a real environment.

Health endpoints do not require authentication. `/api/messages` on Agent API requires `Authorization: Bearer <AGENT_API_INTERNAL_TOKEN>`.

Example:

```powershell
$headers = @{ Authorization = "Bearer change-me"; "Content-Type" = "application/json" }
$body = @{
  message = @{ text = "Show my issues"; attachments = @() }
  actor = @{ aad_object_id = "local-user"; email = "user@example.com"; display_name = "Local User" }
  teams = @{ tenant_id = "local"; conversation_id = "local-1"; scope = "personal" }
} | ConvertTo-Json -Depth 5
Invoke-RestMethod http://localhost:8000/api/messages -Method Post -Headers $headers -Body $body
```

Run `./scripts/smoke-test.ps1` after Compose is healthy to validate the direct
Jira/Vault path, the OpenClaw tool loop, and an approved Jira write that cannot be
executed twice.
