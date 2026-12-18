$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$FrontendPath = Join-Path $ProjectRoot "frontend"

if (-not (Test-Path (Join-Path $FrontendPath "package.json"))) {
    throw "Frontend package.json was not found."
}
Set-Location $FrontendPath

if (-not (Test-Path "node_modules")) {
    Write-Host "Installing locked frontend dependencies..." -ForegroundColor Yellow
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed." }
}

Write-Host "Starting OneHealthNet frontend at http://127.0.0.1:5173" -ForegroundColor Cyan
Write-Host "API requests are proxied to the local FastAPI service." -ForegroundColor Gray
npm run dev
