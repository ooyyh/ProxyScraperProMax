# Triggers the ProxyScraper ProMax update workflow via GitHub's API.
# Used by a Windows Scheduled Task as a bridge while GitHub's own cron
# scheduler is not firing for this account.
#
# The token is read from the Windows Credential Manager through git's
# credential helper, so it is never stored in this file.

$ErrorActionPreference = 'Stop'

$repo = 'ooyyh/ProxyScraperProMax'
$workflow = 'pool-update.yml'
$ref = 'main'

$logDir = Join-Path $env:LOCALAPPDATA 'pspm'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir 'trigger.log'

function Write-Log([string]$message) {
    "$(Get-Date -Format o) $message" | Add-Content -Path $log -Encoding UTF8
}

try {
    $lines = "protocol=https`nhost=github.com`n`n" | git credential fill
    $token = ($lines | Where-Object { $_ -like 'password=*' }) -replace '^password=', ''
    if (-not $token) {
        Write-Log 'no token from credential helper'
        exit 1
    }

    $headers = @{
        Authorization = "Bearer $token"
        Accept        = 'application/vnd.github+json'
        'User-Agent'  = 'pspm-scheduled-task'
    }
    $body = '{"ref":"main"}'

    Invoke-RestMethod `
        -Uri "https://api.github.com/repos/$repo/actions/workflows/$workflow/dispatches" `
        -Method Post -Headers $headers -Body $body `
        -ContentType 'application/json' -TimeoutSec 30 | Out-Null

    Write-Log 'dispatch ok'
} catch {
    Write-Log ("dispatch failed: " + $_.Exception.Message)
    exit 1
}
