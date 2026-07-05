$ErrorActionPreference = "Stop"

$serviceHeaders = @{
    Authorization = "Bearer change-me"
    "Content-Type" = "application/json"
}

foreach ($endpoint in @(
    "http://localhost:8000/health",
    "http://localhost:8001/health",
    "http://localhost:8002/health",
    "http://localhost:18789/healthz"
)) {
    $ready = $false
    foreach ($attempt in 1..30) {
        try {
            Invoke-RestMethod -Uri $endpoint -TimeoutSec 2 | Out-Null
            $ready = $true
            break
        }
        catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $ready) {
        throw "Service did not become ready: $endpoint"
    }
}

$linkSessionBody = @{
    actor = @{
        aad_object_id = "smoke-aad-user"
        email = "demo.user@example.com"
        display_name = "Demo User"
    }
    teams = @{
        tenant_id = "local"
        conversation_id = "smoke-link-$([guid]::NewGuid())"
        scope = "personal"
    }
} | ConvertTo-Json -Depth 6 -Compress

$linkSession = Invoke-RestMethod `
    -Uri "http://localhost:8000/api/jira/link-session" `
    -Method Post `
    -Headers $serviceHeaders `
    -Body ([Text.Encoding]::UTF8.GetBytes($linkSessionBody))

$linkToken = [Uri]::UnescapeDataString(([Uri]$linkSession.url).Fragment.Replace("#token=", ""))
$linkPage = Invoke-WebRequest `
    -Uri "http://localhost:8000/jira/link" `
    -UseBasicParsing
if ($linkPage.Headers["Cache-Control"] -ne "no-store" -or $linkPage.Content -notmatch "Personal access token") {
    throw "Secure Jira link page validation failed"
}

$linkBody = @{
    token = $linkToken
    jira_base_url = "http://jira-fake:8080"
    pat = "demo-pat-123"
} | ConvertTo-Json -Depth 4 -Compress

$link = Invoke-RestMethod `
    -Uri "http://localhost:8000/jira/link-session" `
    -Method Post `
    -ContentType "application/json" `
    -Body ([Text.Encoding]::UTF8.GetBytes($linkBody))

try {
    Invoke-RestMethod `
        -Uri "http://localhost:8000/jira/link-session" `
        -Method Post `
        -ContentType "application/json" `
        -Body ([Text.Encoding]::UTF8.GetBytes($linkBody)) | Out-Null
    throw "A consumed Jira link session was accepted twice"
}
catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 410) {
        throw
    }
}

$toolBody = @{
    actor = @{
        user_id = $link.user_id
        aad_object_id = "smoke-aad-user"
        email = "demo.user@example.com"
        display_name = "Demo User"
    }
    conversation = @{
        tenant_id = "local"
        conversation_id = "smoke-conversation"
        scope = "personal"
    }
    arguments = @{
        jql = "project = DEMO"
        max_results = 10
    }
} | ConvertTo-Json -Depth 8

$search = Invoke-RestMethod `
    -Uri "http://localhost:8001/tools/jira.search_issues" `
    -Method Post `
    -Headers $serviceHeaders `
    -Body $toolBody

if (-not $search.ok -or $search.data.total -ne 1 -or $search.data.issues[0].key -ne "DEMO-1") {
    throw "Jira read-only smoke test failed"
}

$messageBody = @{
    message = @{
        text = "Show my issues in project DEMO"
        attachments = @()
    }
    actor = @{
        aad_object_id = "smoke-aad-user"
        email = "demo.user@example.com"
        display_name = "Demo User"
    }
    teams = @{
        tenant_id = "local"
        conversation_id = "smoke-$([guid]::NewGuid())"
        scope = "personal"
    }
} | ConvertTo-Json -Depth 8 -Compress

$messageBytes = [Text.Encoding]::UTF8.GetBytes($messageBody)
$agentResponse = Invoke-RestMethod `
    -Uri "http://localhost:8000/api/messages" `
    -Method Post `
    -Headers $serviceHeaders `
    -Body $messageBytes `
    -TimeoutSec 120

if ($agentResponse.type -ne "message" -or $agentResponse.text -notmatch "DEMO-1") {
    throw "OpenClaw end-to-end smoke test failed"
}

$writeConversation = "smoke-write-$([guid]::NewGuid())"
$writeMessageBody = @{
    message = @{ text = "Create a bug in project DEMO"; attachments = @() }
    actor = @{
        aad_object_id = "smoke-aad-user"
        email = "demo.user@example.com"
        display_name = "Demo User"
    }
    teams = @{
        tenant_id = "local"
        conversation_id = $writeConversation
        scope = "personal"
    }
} | ConvertTo-Json -Depth 8 -Compress

$writeProposal = Invoke-RestMethod `
    -Uri "http://localhost:8000/api/messages" `
    -Method Post `
    -Headers $serviceHeaders `
    -Body ([Text.Encoding]::UTF8.GetBytes($writeMessageBody)) `
    -TimeoutSec 120

if (-not $writeProposal.approval_card.approval_id) {
    throw "Jira write did not produce an approval card"
}

$decisionBody = @{
    actor = @{
        aad_object_id = "smoke-aad-user"
        email = "demo.user@example.com"
        display_name = "Demo User"
    }
    teams = @{
        tenant_id = "local"
        conversation_id = $writeConversation
        scope = "personal"
    }
} | ConvertTo-Json -Depth 6 -Compress

$approvalUri = "http://localhost:8000/api/approvals/$($writeProposal.approval_card.approval_id)/approve"
$approvalResult = Invoke-RestMethod `
    -Uri $approvalUri `
    -Method Post `
    -Headers $serviceHeaders `
    -Body ([Text.Encoding]::UTF8.GetBytes($decisionBody)) `
    -TimeoutSec 60

if ($approvalResult.status -ne "executed") {
    throw "Approved Jira write was not executed"
}

try {
    Invoke-RestMethod `
        -Uri $approvalUri `
        -Method Post `
        -Headers $serviceHeaders `
        -Body ([Text.Encoding]::UTF8.GetBytes($decisionBody)) `
        -TimeoutSec 60 | Out-Null
    throw "A consumed approval was executed twice"
}
catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 409) {
        throw
    }
}

$jiraState = Invoke-RestMethod -Uri "http://localhost:8080/__test/state"
if ($jiraState.created_issues.Count -lt 1) {
    throw "Jira fake did not record the approved write"
}

Write-Output "Smoke test passed: linked $($link.jira_username), found DEMO-1, and executed one approved Jira write exactly once."
