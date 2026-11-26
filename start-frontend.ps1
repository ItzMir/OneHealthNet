
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "       ONEHEALTHNET FRONTEND" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

$ProjectRoot = $PSScriptRoot
$FrontendPath = Join-Path $ProjectRoot "frontend"

if (-not (Test-Path (Join-Path $FrontendPath "package.json"))) {
    Write-Host "ERROR: Frontend folder not found." -ForegroundColor Red
    exit 1
}

Set-Location $FrontendPath

# Install dependencies only when missing.
if (-not (Test-Path "node_modules")) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Yellow

    if (Test-Path "package-lock.json") {
        npm ci
    } else {
        npm install
    }

    if ($LASTEXITCODE -ne 0) {
        Write-Host "Dependency installation failed." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Building latest frontend..." -ForegroundColor Cyan

npm run build

if ($LASTEXITCODE -ne 0) {
    Write-Host "Frontend build failed. Fix the errors before continuing." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Frontend build successful." -ForegroundColor Green
Write-Host "Local website: http://127.0.0.1:4173"
Write-Host ""
Write-Host "Starting Vite preview..." -ForegroundColor Cyan

npx --no-install vite preview --host 127.0.0.1 --port 4173 --strictPort

Write-Host ""
Write-Host "Frontend stopped." -ForegroundColor Yellow
