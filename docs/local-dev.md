# Local development

Copy `.env.example` to `.env` and change the database and internal service passwords. Docker Compose starts PostgreSQL, Redis, and the four application services. It does not start Jira, OpenClaw, or vLLM; those connections will be introduced behind service interfaces in later slices.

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
