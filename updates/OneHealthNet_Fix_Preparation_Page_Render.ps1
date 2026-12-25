$ErrorActionPreference = 'Stop'

$Frontend = 'C:\Mir\OneHealthNet\OneHealthNet System\frontend'
$Page = Join-Path $Frontend 'src\views\RecommendationsPage.vue'

if (-not (Test-Path -LiteralPath $Page)) {
    throw "Preparation page not found: $Page"
}

$Source = [System.IO.File]::ReadAllText($Page)
$Needle = 'const progressStore = useProgressStore();'
$Declaration = 'const roadmapSummaries = computed(() => progressStore.roadmaps);'

if ($Source.Contains($Declaration)) {
    Write-Host 'PATCH: roadmapSummaries is already defined; no source change needed.' -ForegroundColor Yellow
}
else {
    if (-not $Source.Contains($Needle)) {
        throw 'Could not find the expected progress store declaration. No source file was changed.'
    }

    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $Backup = "$Page.renderfix_$Stamp.bak"
    Copy-Item -LiteralPath $Page -Destination $Backup

    $Replacement = $Needle + "`r`n" + $Declaration
    $Updated = $Source.Replace($Needle, $Replacement)

    if ($Updated -eq $Source -or -not $Updated.Contains($Declaration)) {
        throw 'Patch insertion failed. Original file remains backed up.'
    }

    $Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Page, $Updated, $Utf8NoBom)
    Write-Host "PATCH: PASS" -ForegroundColor Green
    Write-Host "Backup: $Backup"
}

# Confirm the template reference has a corresponding script declaration.
$FinalSource = [System.IO.File]::ReadAllText($Page)
if (-not $FinalSource.Contains('v-if="roadmapSummaries.length"') -or
    -not $FinalSource.Contains($Declaration)) {
    throw 'Preparation-page render reference/declaration check failed.'
}
Write-Host 'ROADMAP BINDING CHECK: PASS' -ForegroundColor Green

# Build the real frontend to catch Vue/template compilation errors.
Set-Location $Frontend
Write-Host "`nBuilding frontend..." -ForegroundColor Cyan
npm run build
if ($LASTEXITCODE -ne 0) {
    throw 'Frontend build failed. Review the build output; do not delete dependencies or reset the project.'
}
Write-Host "`nFRONTEND BUILD: PASS" -ForegroundColor Green
Write-Host 'Vite dev server should hot-reload the changed Vue component.'
Write-Host 'Next: hard-refresh the browser at http://127.0.0.1:5173/recommendations using Ctrl+Shift+R.'
