param(
  [Parameter(Mandatory)][string]$AgentId,
  [Parameter(Mandatory)][string]$Name,
  [Parameter(Mandatory)][string]$Model,
  [int]$DocVersion = 2,
  [int]$MaxSeconds = 900,
  [string]$ClaimDir = ".",
  [string]$EnvFile = ".env",
  [string]$Base = "https://appbunker.org/masterbuilder"
)
$ErrorActionPreference = "Stop"
$token = ((Get-Content -LiteralPath $EnvFile |
  Where-Object { $_ -match '^MASTERBUILDER_API_TOKEN=' }) -replace '^MASTERBUILDER_API_TOKEN=','').Trim()
if (-not $token) { Write-Host "[wait] FATAL: no MASTERBUILDER_API_TOKEN in $EnvFile"; exit 1 }
$auth = "Bearer $token"

function Invoke-Json($method, $url, $body = $null) {
  $headers = @{ Authorization = $auth }
  if ($null -ne $body) {
    $headers["Content-Type"] = "application/json"
    return Invoke-RestMethod -Method $method -Uri $url -Headers $headers -Body ($body | ConvertTo-Json -Compress)
  }
  return Invoke-RestMethod -Method $method -Uri $url -Headers $headers
}
function Emit($obj) { $obj | ConvertTo-Json -Depth 12; exit 0 }
function Check-Version($seen) {
  if ($DocVersion -gt 0 -and $seen -gt 0 -and $seen -ne $DocVersion) {
    Emit ([pscustomobject]@{ reload = $true; reason = "doc-version-changed"
      fromVersion = $DocVersion; agentDocVersion = $seen
      agentDocUrl = "$Base/docs/agent.md" })
  }
}

foreach ($file in @(Get-ChildItem -LiteralPath $ClaimDir -Filter 'mb-claim.*.json' -File -ErrorAction SilentlyContinue |
                    Sort-Object CreationTimeUtc)) {
  try { $held = Get-Content -LiteralPath $file.FullName -Raw | ConvertFrom-Json } catch {
    Move-Item -LiteralPath $file.FullName -Destination "$($file.FullName).corrupt" -Force
    Write-Host "[wait] UNREADABLE claim file kept as corrupt"
    continue
  }
  if (-not $held.taskId) { continue }
  try { $check = Invoke-Json GET "$Base/api/tasks/$($held.taskId)" } catch {
    Emit ([pscustomobject]@{ reason = "claim-unverified"; taskId = $held.taskId; claimFile = $file.FullName })
  }
  $live = $check.task
  if ($live -and $live.status -eq "running" -and $live.agentId -eq $AgentId) {
    Emit ([pscustomobject]@{ reason = "recovered"; taskId = $live.taskId; task = $live; claimFile = $file.FullName })
  }
  Remove-Item -LiteralPath $file.FullName -Force
}

$claimFile = Join-Path $ClaimDir "mb-claim.$PID.json"
$deadline = (Get-Date).AddSeconds($MaxSeconds)
$lastVersionCheck = Get-Date
while ($true) {
  $remaining = [int][Math]::Floor(($deadline - (Get-Date)).TotalSeconds)
  if ($remaining -le 0) { break }
  $body = @{ name = $Name; model = $Model; waitSeconds = [Math]::Min(170, $remaining) }
  try {
    $r = Invoke-Json POST "$Base/api/agents/$AgentId/wait" $body
  } catch {
    Write-Host "[wait] queue request failed: $_"
    Start-Sleep -Seconds 10
    continue
  }
  if ($r.warning) { Write-Host "[wait] WARNING: $($r.warning)" }
  if ($r.task) {
    $r | Add-Member -NotePropertyName claimFile -NotePropertyValue $claimFile -Force
    $r | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $claimFile -Encoding UTF8
    Emit $r
  }
  Check-Version ([int]$r.agentDocVersion)
  if (((Get-Date) - $lastVersionCheck).TotalSeconds -ge 3600) {
    $lastVersionCheck = Get-Date
    try { Check-Version ([int](Invoke-RestMethod "$Base/config").agentDocVersion) } catch {
      Write-Host "[wait] hourly doc-version check failed: $_"
    }
  }
  Write-Host "[wait] $($r.reason); ready=$($r.ready) claimable=$($r.claimable) waiting=$($r.waiting) — re-arming"
  if ($r.reason -eq "busy") { Start-Sleep -Seconds 5 }
}
Emit ([pscustomobject]@{ reason = "rearm"; task = $null; maxSeconds = $MaxSeconds })
