<#
.SYNOPSIS
    One-time local development setup on Windows.
.DESCRIPTION
    Creates the Python virtual environment, installs dependencies, creates .env with
    freshly generated secrets (only if .env does not exist yet), starts PostgreSQL and
    Redis in Docker, and applies database migrations.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$python = Join-Path $backend ".venv\Scripts\python.exe"

Write-Host "==> Python virtual environment" -ForegroundColor Cyan
if (-not (Test-Path $python)) {
    py -3.13 -m venv (Join-Path $backend ".venv")
    if (-not $?) { throw "Could not create the venv. Install Python 3.12+ from python.org." }
}
& $python -m pip install --upgrade pip --quiet
& $python -m pip install -r (Join-Path $backend "requirements-dev.txt") --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

Write-Host "==> .env file" -ForegroundColor Cyan
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    Write-Host "    .env already exists - leaving it unchanged."
} else {
    Push-Location $backend
    try {
        $values = @{
            "POSTGRES_PASSWORD"    = (& $python -c "import secrets; print(secrets.token_hex(24))")
            "ENCRYPTION_KEY"       = (& $python -m app.cli generate-key)
            "JWT_SECRET_KEY"       = (& $python -m app.cli generate-secret)
            "WEBHOOK_SECRET_TOKEN" = (& $python -m app.cli generate-secret)
        }
    } finally { Pop-Location }
    $lines = Get-Content (Join-Path $root ".env.example") -Encoding utf8 | ForEach-Object {
        $key = ($_ -split "=", 2)[0]
        if (-not $_.StartsWith("#") -and $values.ContainsKey($key)) { "$key=$($values[$key])" } else { $_ }
    }
    [IO.File]::WriteAllLines($envFile, [string[]]$lines, (New-Object System.Text.UTF8Encoding $false))
    Write-Host "    Created .env with generated secrets. Add TELEGRAM_BOT_TOKEN and AI keys yourself."
}

Write-Host "==> PostgreSQL and Redis (Docker)" -ForegroundColor Cyan
Push-Location $root
try {
    docker compose up -d --wait postgres redis
    if ($LASTEXITCODE -ne 0) { throw "docker compose failed. Is Docker Desktop running? Is port 5432/6379 free? (see README)" }
} finally { Pop-Location }

Write-Host "==> Database migrations" -ForegroundColor Cyan
Push-Location $backend
try {
    & $python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "alembic upgrade failed" }
    & $python -m app.cli check
} finally { Pop-Location }

Write-Host "`nSetup complete." -ForegroundColor Green
