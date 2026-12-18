$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$BackendPath = Join-Path $ProjectRoot "backend"
$PythonPath = Join-Path $BackendPath ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonPath)) {
    Write-Host "Backend virtual environment not found: $PythonPath" -ForegroundColor Red
    Write-Host "Create it with: py -3.11 -m venv backend\.venv" -ForegroundColor Yellow
    exit 1
}

Set-Location $BackendPath
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created backend\.env from .env.example. Review its settings." -ForegroundColor Yellow
}

Write-Host "Starting OneHealthNet FastAPI backend on http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host "API health: http://127.0.0.1:8000/api/health" -ForegroundColor Gray
& $PythonPath -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
