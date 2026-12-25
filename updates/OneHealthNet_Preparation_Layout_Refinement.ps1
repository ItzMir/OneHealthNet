$ErrorActionPreference = 'Stop'

$Frontend = 'C:\Mir\OneHealthNet\OneHealthNet System\frontend'
$Page = Join-Path $Frontend 'src\views\RecommendationsPage.vue'
$Marker = '/* OneHealthNet preparation layout refinement v1 */'

if (-not (Test-Path -LiteralPath $Page)) {
    throw "Preparation page not found: $Page"
}
if (-not (Test-Path -LiteralPath (Join-Path $Frontend 'package.json'))) {
    throw "Frontend package.json not found: $Frontend"
}

$Source = [System.IO.File]::ReadAllText($Page)
foreach ($Required in @(
    '<style scoped>',
    'class="prep-guide glass-panel"',
    'class="guide-grid"',
    'class="roadmap-snapshot-grid"',
    'class="roadmap-snapshot-card"'
)) {
    if (-not $Source.Contains($Required)) {
        throw "Expected preparation-page structure was not found: $Required. No changes made."
    }
}

if ($Source.Contains($Marker)) {
    Write-Host 'LAYOUT PATCH: already installed; no source change required.' -ForegroundColor Yellow
}
else {
    $StyleClose = $Source.LastIndexOf('</style>')
    if ($StyleClose -lt 0) {
        throw 'Could not find the end of the scoped style block. No changes made.'
    }

    $Css = @'

/* OneHealthNet preparation layout refinement v1 */
.recs {
  width: 100%;
  min-width: 0;
}
.recs > .container {
  width: 100%;
  max-width: 1384px;
  min-width: 0;
  margin-inline: auto;
}
.recs .section-head {
  max-width: 920px;
  margin-bottom: 30px;
}
.recs .section-sub {
  max-width: 92ch;
}
.prep-guide {
  min-width: 0;
  padding: clamp(20px, 2vw, 32px);
  margin-bottom: 28px;
}
.guide-heading {
  align-items: center;
  flex-wrap: wrap;
}
.guide-heading > div {
  min-width: 0;
  flex: 1 1 320px;
}
.guide-heading h2 {
  line-height: 1.25;
}
.ai-label,
.fallback-label {
  flex: 0 0 auto;
}
.guide-disclaimer {
  max-width: 105ch;
}
.screening-overview {
  padding: clamp(16px, 1.6vw, 24px);
  margin: 20px 0 24px;
}
.recorded-measurement-grid {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}
.recorded-measurement-grid > div {
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 4px;
  padding: 10px 12px;
}
.recorded-measurement-grid span,
.recorded-measurement-grid strong {
  min-width: 0;
  overflow-wrap: anywhere;
}
.screening-explanation {
  padding: 16px 0;
}
.screening-explanation > p {
  max-width: 110ch;
  line-height: 1.65;
}
.model-signal-list {
  row-gap: 8px;
}
.model-signal-list span {
  max-width: 100%;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.guide-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  align-items: stretch;
  gap: 16px;
}
.guide-grid section {
  min-width: 0;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 19px;
}
.guide-grid h3 {
  min-height: 2.35em;
  line-height: 1.3;
  margin-bottom: 12px;
}
.guide-grid ul {
  margin: 0;
  padding-left: 19px;
  gap: 11px;
}
.guide-grid li {
  overflow-wrap: anywhere;
  line-height: 1.6;
}
.missing-info {
  margin-top: 22px;
  padding-top: 19px;
}
.roadmap-snapshot {
  min-width: 0;
  margin: 30px 0 0;
  padding: clamp(18px, 1.8vw, 26px);
}
.roadmap-snapshot .evidence-heading {
  align-items: center;
  flex-wrap: wrap;
  gap: 12px 20px;
  margin-bottom: 0;
}
.roadmap-snapshot .evidence-heading > div {
  min-width: 0;
}
.roadmap-snapshot .evidence-heading a {
  color: var(--teal-soft);
  font-size: .82rem;
  white-space: nowrap;
}
.roadmap-snapshot-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-top: 18px;
}
.roadmap-snapshot-card {
  min-width: 0;
  padding: 15px;
  border: 1px solid var(--border-glass);
  border-radius: 12px;
  background: rgba(148, 178, 220, .045);
}
.snapshot-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.snapshot-top strong {
  min-width: 0;
  font-size: .84rem;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.snapshot-top span {
  flex: 0 0 auto;
  color: var(--teal-soft);
  font-size: .78rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.roadmap-snapshot-card p {
  margin-top: 8px;
  font-size: .75rem;
  line-height: 1.5;
}
.evidence-section {
  margin-top: 34px;
}
.evidence-heading {
  flex-wrap: wrap;
  gap: 10px 18px;
}
.guidance-list {
  align-items: stretch;
}
.guidance-card {
  min-width: 0;
  height: 100%;
}
.guidance-card p,
.evidence p {
  overflow-wrap: anywhere;
}

@media (max-width: 1080px) {
  .guide-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .recorded-measurement-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .roadmap-snapshot-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 720px) {
  .recs > .container {
    padding-inline: 18px;
  }
  .prep-guide {
    padding: 18px;
  }
  .guide-grid {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .guide-grid h3 {
    min-height: 0;
  }
  .recorded-measurement-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .roadmap-snapshot {
    padding: 18px;
  }
  .roadmap-snapshot-grid {
    grid-template-columns: 1fr;
    gap: 10px;
  }
  .screening-explanation-head {
    align-items: flex-start;
  }
  .screening-explanation-head span {
    text-align: right;
  }
}

@media (max-width: 420px) {
  .recorded-measurement-grid {
    grid-template-columns: 1fr;
  }
  .guide-heading {
    gap: 10px;
  }
  .ai-label,
  .fallback-label {
    white-space: normal;
  }
}
'@

    $Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $Backup = "$Page.layout_$Stamp.bak"
    Copy-Item -LiteralPath $Page -Destination $Backup

    $Updated = $Source.Insert($StyleClose, $Css)
    if (-not $Updated.Contains($Marker)) {
        throw 'Layout patch insertion failed. The original backup is preserved.'
    }

    $Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Page, $Updated, $Utf8NoBom)
    Write-Host 'LAYOUT PATCH: PASS' -ForegroundColor Green
    Write-Host "Backup: $Backup"
}

# Check the layout rules are present before building.
$FinalSource = [System.IO.File]::ReadAllText($Page)
foreach ($Required in @(
    'grid-template-columns: repeat(3, minmax(0, 1fr));',
    '.roadmap-snapshot-grid {',
    '.roadmap-snapshot-card {',
    '@media (max-width: 1080px)',
    '@media (max-width: 720px)'
)) {
    if (-not $FinalSource.Contains($Required)) {
        throw "Layout verification failed: $Required"
    }
}
Write-Host 'RESPONSIVE LAYOUT CHECK: PASS' -ForegroundColor Green

Set-Location $Frontend
Write-Host "`nBuilding frontend..." -ForegroundColor Cyan
npm run build
if ($LASTEXITCODE -ne 0) {
    throw 'Frontend build failed. Source backup is available; do not reset or reinstall dependencies.'
}
Write-Host "`nFRONTEND BUILD: PASS" -ForegroundColor Green
Write-Host 'Hard-refresh http://127.0.0.1:5173/recommendations with Ctrl+Shift+R.'
