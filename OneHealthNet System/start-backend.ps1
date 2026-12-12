
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "       ONEHEALTHNET BACKEND" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

$ProjectRoot = $PSScriptRoot
$BackendPath = Join-Path $ProjectRoot "backend"
$PythonPath = Join-Path $BackendPath ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonPath)) {
    Write-Host "ERROR: Backend virtual environment not found." -ForegroundColor Red
    Write-Host "Expected: $PythonPath"
    exit 1
}

# Ask for the Gemini key securely whenever it is not loaded.
if ([string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY)) {
    Write-Host "Gemini API key is needed for the Research Assistant." -ForegroundColor Yellow

    $SecureKey = Read-Host "Enter your Gemini API key" -AsSecureString
    $env:GEMINI_API_KEY = [System.Net.NetworkCredential]::new("", $SecureKey).Password
    Remove-Variable SecureKey

    if ([string]::IsNullOrWhiteSpace($env:GEMINI_API_KEY)) {
        Write-Host "ERROR: No API key was entered." -ForegroundColor Red
        exit 1
    }
}

# Use the model that successfully passed your API test.
$env:GEMINI_MODEL = "gemini-3.5-flash-lite"

Write-Host "Gemini API key loaded." -ForegroundColor Green
Write-Host "Gemini model: $env:GEMINI_MODEL"
Write-Host "Backend: http://127.0.0.1:8000"
Write-Host "API documentation: http://127.0.0.1:8000/docs"
Write-Host ""
Write-Host "Starting FastAPI..." -ForegroundColor Cyan

Set-Location $BackendPath

& $PythonPath -m uvicorn app.main:app --host 127.0.0.1 --port 8000

Write-Host ""
Write-Host "Backend stopped." -ForegroundColor Yellow
