# DEPRECATED: bounded legacy fallback only. New workers use the independently supervised
# python3 webapp/masterbuilder/worker/worker.py run --config <path>; see docs/worker.md
# under webapp/masterbuilder/. Do not copy this script into agent instructions.
param(
  [Parameter(Mandatory)][string]$AgentId,
  [Parameter(Mandatory)][string]$Name,
  [Parameter(Mandatory)][string]$Model,
  [int]$DocVersion = 14,
  [int]$MaxSeconds = 900,
  [string]$ClaimDir = ".",
  [string]$EnvFile = (Join-Path $PSScriptRoot '.env'),
  [string]$Base,
  [switch]$ScheduledWorker
)
$ErrorActionPreference = "Stop"

$settings = @{}
foreach ($line in Get-Content -LiteralPath $EnvFile) {
  if ($line -match '^\s*(?:export\s+)?(MASTERBUILDER_(?:PRODUCTION_URL|API_TOKEN))\s*=\s*(.*)$') {
    $settings[$Matches[1]] = $Matches[2].Trim().Trim('"', "'")
  }
}
$queue = ([string]$settings['MASTERBUILDER_PRODUCTION_URL']).TrimEnd('/')
if (-not $queue) { throw 'Set MASTERBUILDER_PRODUCTION_URL in the selected environment file.' }
if ($Base -and $Base.TrimEnd('/') -cne $queue) { throw '-Base must match MASTERBUILDER_PRODUCTION_URL.' }
$uri = $null
if (-not [Uri]::TryCreate($queue, [UriKind]::Absolute, [ref]$uri) -or
    $uri.Scheme -ne 'https' -or -not $uri.Host -or $uri.UserInfo -or $uri.Query -or $uri.Fragment -or
    $uri.AbsolutePath -cne '/masterbuilder') {
  throw 'MASTERBUILDER_PRODUCTION_URL must be an HTTPS queue URL ending in /masterbuilder.'
}
$Base = $queue
$token = $settings['MASTERBUILDER_API_TOKEN']
if (-not $token) { Write-Host "[wait] FATAL: no MASTERBUILDER_API_TOKEN in $EnvFile"; exit 1 }
$auth = "Authorization: Bearer $token"
$sha = [System.Security.Cryptography.SHA256]::Create()
try {
  $queueId = [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($Base))).Replace('-', '')
} finally { $sha.Dispose() }
$claimPrefix = "mb-claim.$queueId"

function Emit($obj) { $obj | ConvertTo-Json -Depth 12; exit 0 }

function Test-DocVersion([int]$seen) {
  if ($DocVersion -gt 0 -and $seen -gt 0 -and $seen -ne $DocVersion) {
    Emit ([pscustomobject]@{
      reload          = $true
      reason          = "doc-version-changed"
      fromVersion     = $DocVersion
      agentDocVersion = $seen
      agentDocUrl     = "$Base/docs/agent.md"
    })
  }
}

foreach ($file in @(Get-ChildItem -LiteralPath $ClaimDir -Filter "$claimPrefix.*.json" -File -ErrorAction SilentlyContinue |
                    Sort-Object CreationTimeUtc)) {
  $held = $null
  try { $held = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json } catch {
    $dead = "$($file.FullName).corrupt"
    Move-Item -LiteralPath $file.FullName -Destination $dead -Force
    Write-Host "[wait] UNREADABLE claim file, kept as $dead"
    continue
  }
  if (-not ($held -and $held.taskId)) {
    $dead = "$($file.FullName).corrupt"
    Move-Item -LiteralPath $file.FullName -Destination $dead -Force
    Write-Host "[wait] UNREADABLE claim file, kept as $dead — a task may still be running unclaimed"
    continue
  }

  $raw = curl.exe -s -S --max-time 30 -w "`n%{http_code}" "$Base/api/tasks/$($held.taskId)" -H $auth 2>&1
  $lines = (($raw | Out-String).TrimEnd("`r","`n")) -split "`n"
  $code = $lines[-1].Trim()
  if ($code -ne "200" -and $code -ne "404") {
    Write-Host "[wait] cannot verify held claim $($held.taskId) (HTTP $code) — keeping $($file.Name)"
    Emit ([pscustomobject]@{
      reason     = "claim-unverified"
      taskId     = $held.taskId
      claimFile  = $file.FullName
      httpStatus = $code
    })
  }
  $live = $null
  if ($code -eq "200") {
    $live = (($lines[0..($lines.Count - 2)] -join "`n") | ConvertFrom-Json).task
  }
  if ($live -and $live.status -eq "running" -and $live.agentId -eq $AgentId) {
    Write-Host "[wait] recovered an unfinished claim from $($file.Name)"
    Emit ([pscustomobject]@{
      reason    = "recovered"
      taskId    = $live.taskId
      task      = $live
      claimFile = $file.FullName
    })
  }
  Write-Host "[wait] LOST CLAIM $($held.taskId): status=$($live.status) agent=$($live.agentId) — discarding"
  Remove-Item -LiteralPath $file.FullName -Force
}

$claimFile = Join-Path $ClaimDir "$claimPrefix.$PID.json"
$deadline = (Get-Date).AddSeconds($MaxSeconds)
$lastVersionCheck = Get-Date

while ($true) {
  $remaining = [int][Math]::Floor(($deadline - (Get-Date)).TotalSeconds)
  if ($remaining -le 0) { break }
  $body = @{ name = $Name; model = $Model; waitSeconds = [Math]::Min(170, $remaining) } | ConvertTo-Json -Compress

  $out = curl.exe -s -S --max-time ([Math]::Min(200, $remaining + 30)) -w "`n%{http_code}" `
    -X POST "$Base/api/agents/$AgentId/wait" `
    -H $auth -H "Content-Type: application/json" -d $body 2>&1
  $text = ($out | Out-String).TrimEnd("`r","`n")
  $lines = $text -split "`n"
  $code = $lines[-1].Trim()
  $json = $lines[0..($lines.Count - 2)] -join "`n"

  if ($code -ne "200") {
    Write-Host "[wait] HTTP $code :: $json"
    Start-Sleep -Seconds 10
    continue
  }
  $r = $json | ConvertFrom-Json
  if ($r.warning) { Write-Host "[wait] WARNING: $($r.warning)" }
  if ($r.task) {
    $r | Add-Member -NotePropertyName claimFile -NotePropertyValue $claimFile -Force
    $r | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $claimFile -Encoding UTF8
    Emit $r
  }

  Test-DocVersion ([int]$r.agentDocVersion)

  if (((Get-Date) - $lastVersionCheck).TotalSeconds -ge 3600) {
    $lastVersionCheck = Get-Date
    try {
      $cfg = curl.exe -s -S --max-time 30 "$Base/config" | ConvertFrom-Json
      Write-Host "[wait] hourly doc-version check: $($cfg.agentDocVersion) (running $DocVersion)"
      Test-DocVersion ([int]$cfg.agentDocVersion)
    } catch {
      Write-Host "[wait] hourly doc-version check failed: $_"
    }
  }

  Write-Host "[wait] $($r.reason); ready=$($r.ready) claimable=$($r.claimable) waiting=$($r.waiting) — re-arming"
  if ($r.reason -eq "busy") {
    if ($ScheduledWorker) {
      Emit ([pscustomobject]@{ reason = "busy"; ready = $r.ready; waiting = $r.waiting })
    }
    Start-Sleep -Seconds 5
  }
}

Emit ([pscustomobject]@{ reason = "rearm"; task = $null; maxSeconds = $MaxSeconds })
