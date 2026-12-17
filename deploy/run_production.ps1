$ErrorActionPreference = "Stop"

$BackendDir = Resolve-Path (Join-Path $PSScriptRoot "..\backend")
$EnvFile = Join-Path $BackendDir ".env"

if (-not (Test-Path $EnvFile)) {
    throw "Missing $EnvFile. Copy .env.production.example to .env and configure PostgreSQL, JWT_SECRET, CORS_ORIGINS, and admin password first."
}

$envLines = Get-Content $EnvFile | Where-Object { $_ -match "^[A-Za-z0-9_]+=.*" }
$envMap = @{}
foreach ($line in $envLines) {
    $k, $v = $line -split "=", 2
    $envMap[$k.Trim()] = $v.Trim()
}

if ($envMap["APP_ENV"] -ne "production") {
    Write-Warning "APP_ENV is '$($envMap["APP_ENV"])' (recommended: production)."
}
if ($envMap["APP_DEBUG"] -eq "true") {
    Write-Warning "APP_DEBUG is true (recommended: false for production)."
}
if (-not $envMap["JWT_SECRET"] -or $envMap["JWT_SECRET"] -like "<*") {
    throw "JWT_SECRET must be set to a persistent random secret in .env."
}
if ($envMap["DEFAULT_ADMIN_PASSWORD"] -in @("", "change_me_operator_pass", "gavi_sms_admin_2026", "<SET_STRONG_UNIQUE_PASSWORD>")) {
    throw "Replace DEFAULT_ADMIN_PASSWORD in .env before starting production server."
}

Write-Host "Starting GaviSMS Backend on 127.0.0.1:8003 (workers=1 for in-process outbox worker & WebSocket hub)..." -ForegroundColor Green
Set-Location $BackendDir
python -m uvicorn app.main:app --host 127.0.0.1 --port 8003 --workers 1 --proxy-headers --forwarded-allow-ips="127.0.0.1"
