# Run from PowerShell: .\scripts\start-windows.ps1
# Optional -PureSqlAlchemy rebuilds SQLAlchemy without optional native extensions.
param([switch]$PureSqlAlchemy, [int]$Port = 8000)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
function Assert-Exit([string]$Action) {
    if ($LASTEXITCODE -ne 0) { throw "$Action failed (exit $LASTEXITCODE)." }
}
if (!(Test-Path '.venv\Scripts\python.exe')) {
    python -m venv .venv
    Assert-Exit 'Virtual environment creation'
}
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements-dev.txt
Assert-Exit 'Dependency installation'
if ($PureSqlAlchemy) {
    $env:DISABLE_SQLALCHEMY_CEXT = '1'
    $version = & $python -c "from importlib.metadata import version; print(version('SQLAlchemy'))"
    Assert-Exit 'SQLAlchemy version lookup'
    & $python -m pip install --force-reinstall --no-cache-dir --no-binary=sqlalchemy --no-deps "SQLAlchemy==$version"
    Assert-Exit 'Pure Python SQLAlchemy installation'
}
if (!(Test-Path '.env')) {
    $secret = & $python -c "import secrets; print(secrets.token_urlsafe(48))"
    Assert-Exit 'JWT secret generation'
    (Get-Content .env.example) -replace '^JWT_SECRET=.*', "JWT_SECRET=$secret" | Set-Content -Encoding ascii .env
}
& $python -c "import sqlalchemy; import app.main; print('Application imports OK')"
Assert-Exit 'Application import (try -PureSqlAlchemy if SQLAlchemy DLL is blocked)'
Write-Host "Krikbuzz Live: http://localhost:$Port"
& $python -m uvicorn app.main:app --host 127.0.0.1 --port $Port --reload
Assert-Exit 'Server'
