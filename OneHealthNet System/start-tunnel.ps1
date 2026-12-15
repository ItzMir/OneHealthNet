Write-Host "Public development tunnels are disabled for this project baseline." -ForegroundColor Yellow
Write-Host "Do not expose this local development server to real patients or real health information." -ForegroundColor Red
Write-Host "Use a properly configured HTTPS staging deployment, access controls, backups and monitoring before any external pilot." -ForegroundColor Gray
exit 1
