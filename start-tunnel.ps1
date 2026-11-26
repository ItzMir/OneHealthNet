
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "======================================" -ForegroundColor Cyan
Write-Host "       ONEHEALTHNET PUBLIC TUNNEL" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

$CloudflaredPath = Join-Path $env:USERPROFILE "Downloads\cloudflared\cloudflared.exe"

# Also support cloudflared installed in PATH.
if (-not (Test-Path $CloudflaredPath)) {
    $Command = Get-Command cloudflared -ErrorAction SilentlyContinue

    if ($Command) {
        $CloudflaredPath = $Command.Source
    } else {
        Write-Host "ERROR: cloudflared.exe was not found." -ForegroundColor Red
        exit 1
    }
}

Write-Host "Creating public tunnel to port 4173..." -ForegroundColor Cyan
Write-Host "Keep this terminal running while the public demo is needed."
Write-Host ""

& $CloudflaredPath tunnel --url http://127.0.0.1:4173

Write-Host ""
Write-Host "Cloudflare tunnel stopped." -ForegroundColor Yellow
