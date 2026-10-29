$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\backend"

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating backend virtual environment..." -ForegroundColor Cyan
    python -m venv .venv
}

& ".venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".venv\Scripts\python.exe" test_onehealthnet.py
& ".venv\Scripts\python.exe" -m uvicorn app.main:app --reload --port 8000
