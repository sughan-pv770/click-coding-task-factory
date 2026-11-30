<#
.SYNOPSIS
Official Harbor v0.25.x Docker Validation Runner (Windows PowerShell) — Team Pirates (Track 1)
Runs `harbor lint --select ALL`, `harbor run -a nop` (expect 0.0), and `harbor run -a oracle` (expect 1.0)
for every generated task package under tasks/.
#>
param(
    [string]$TasksDir = "tasks",
    [string]$OutDir = ".harbor_runs\docker_validation"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI not found. Install and start Docker Desktop first."
}
docker info --format "{{.ServerVersion}}" | Out-Null

$harbor = if (Test-Path ".venv\Scripts\harbor.exe") { ".venv\Scripts\harbor.exe" } else { "harbor" }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$taskDirs = Get-ChildItem -Directory $TasksDir | Where-Object { Test-Path (Join-Path $_.FullName "task.toml") }

Write-Host "=== [1/2] Running harbor lint --select ALL ===" -ForegroundColor Cyan
foreach ($td in $taskDirs) {
    Write-Host "  Linting $($td.Name)..."
    & $harbor lint --select ALL $td.FullName
    if ($LASTEXITCODE -ne 0) { throw "harbor lint failed for $($td.Name)" }
}

Write-Host "`n=== [2/2] Running Harbor Docker Validation Matrix (nop=0.0, oracle=1.0) ===" -ForegroundColor Cyan
$failures = 0

foreach ($td in $taskDirs) {
    $nopOut = Join-Path $OutDir "$($td.Name)_nop"
    $oracleOut = Join-Path $OutDir "$($td.Name)_oracle"
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $nopOut, $oracleOut

    Write-Host "`n>>> [$($td.Name)] Baseline (nop)..." -ForegroundColor Yellow
    & $harbor run -p $td.FullName -a nop -k 1 -o $nopOut --no-delete -y
    $nopFile = Get-ChildItem -Recurse -Filter reward.txt $nopOut | Select-Object -First 1
    $nopReward = if ($nopFile) { (Get-Content $nopFile.FullName).Trim() } else { "NULL" }

    Write-Host ">>> [$($td.Name)] Oracle (oracle)..." -ForegroundColor Yellow
    & $harbor run -p $td.FullName -a oracle -k 1 -o $oracleOut --no-delete -y
    $oraFile = Get-ChildItem -Recurse -Filter reward.txt $oracleOut | Select-Object -First 1
    $oraReward = if ($oraFile) { (Get-Content $oraFile.FullName).Trim() } else { "NULL" }

    Write-Host "    Result [$($td.Name)]: nop=$nopReward (expected 0.0) | oracle=$oraReward (expected 1.0)"
    if ($nopReward -notin @("0", "0.0")) { $failures++ }
    if ($oraReward -notin @("1", "1.0")) { $failures++ }
}

if ($failures -gt 0) {
    throw "Harbor Docker validation had $failures failure(s)."
}
Write-Host "`nALL HARBOR DOCKER VALIDATION CHECKS PASSED!" -ForegroundColor Green
