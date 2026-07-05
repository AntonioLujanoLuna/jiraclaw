param(
    [Parameter(Mandatory = $true)][string]$TeamsAppId,
    [Parameter(Mandatory = $true)][string]$BotAppId,
    [Parameter(Mandatory = $true)][string]$PublicHost,
    [Parameter(Mandatory = $true)][string]$ColorIconPath,
    [Parameter(Mandatory = $true)][string]$OutlineIconPath,
    [string]$OutputPath = "jiraclaw-teams.zip"
)

$ErrorActionPreference = "Stop"
$template = Join-Path $PSScriptRoot "..\infra\teams\manifest.template.json"
foreach ($path in @($template, $ColorIconPath, $OutlineIconPath)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required file does not exist: $path"
    }
}

$temp = Join-Path ([IO.Path]::GetTempPath()) "jiraclaw-teams-$([guid]::NewGuid())"
New-Item -ItemType Directory -Path $temp | Out-Null
try {
    $manifest = Get-Content -LiteralPath $template -Raw
    $manifest = $manifest.Replace("{{TEAMS_APP_ID}}", $TeamsAppId)
    $manifest = $manifest.Replace("{{BOT_APP_ID}}", $BotAppId)
    $manifest = $manifest.Replace("{{PUBLIC_HOST}}", $PublicHost)
    $manifest | ConvertFrom-Json | Out-Null
    Set-Content -LiteralPath (Join-Path $temp "manifest.json") -Value $manifest -Encoding utf8NoBOM
    Copy-Item -LiteralPath $ColorIconPath -Destination (Join-Path $temp "color.png")
    Copy-Item -LiteralPath $OutlineIconPath -Destination (Join-Path $temp "outline.png")
    $resolvedOutput = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
    Compress-Archive -Path (Join-Path $temp "*") -DestinationPath $resolvedOutput -Force
    Write-Output "Created Teams package: $resolvedOutput"
}
finally {
    Remove-Item -LiteralPath $temp -Recurse -Force
}
