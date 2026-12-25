$ErrorActionPreference = "Stop"

$Frontend = "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
$MainCss = Join-Path $Frontend "src\assets\styles\main.css"
$NavFile = Join-Path $Frontend "src\components\NavBar.vue"
$AppFile = Join-Path $Frontend "src\App.vue"

foreach ($file in @($MainCss, $NavFile, $AppFile)) {
    if (!(Test-Path -LiteralPath $file)) {
        throw "Required frontend file not found: $file"
    }
}

$cssContent = [System.IO.File]::ReadAllText($MainCss)
$navContent = [System.IO.File]::ReadAllText($NavFile)
$appContent = [System.IO.File]::ReadAllText($AppFile)

$marker = "/* ONEHEALTHNET UX FOUNDATION V1 */"
if ($cssContent.Contains($marker)) {
    throw "UX Foundation V1 already exists in main.css. No files were changed."
}

$navRegex = [regex]::new('(?s)<style scoped>.*?</style>')
$appRegex = [regex]::new('(?s)<style scoped>.*?</style>')
if ($navRegex.Matches($navContent).Count -ne 1) {
    throw "Expected exactly one scoped style block in NavBar.vue. No files were changed."
}
if ($appRegex.Matches($appContent).Count -ne 1) {
    throw "Expected exactly one scoped style block in App.vue. No files were changed."
}

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$Backups = @()
foreach ($file in @($MainCss, $NavFile, $AppFile)) {
    $backup = "$file.uxfoundation_$Stamp.bak"
    Copy-Item -LiteralPath $file -Destination $backup
    $Backups += $backup
}

$GlobalCss = @'

/* ONEHEALTHNET UX FOUNDATION V1 */
:root {
  --bg-void: #07111b;
  --bg-void-2: #0b1825;
  --bg-panel: rgba(17, 31, 47, 0.78);
  --bg-panel-solid: #122234;
  --border-glass: rgba(153, 190, 211, 0.15);
  --border-glass-strong: rgba(105, 218, 203, 0.34);
  --teal: #49d9c3;
  --teal-soft: #79efdc;
  --violet: #a995f5;
  --violet-soft: #c7baff;
  --blue: #63bdf2;
  --text-primary: #f1f6fb;
  --text-secondary: #b7c5d4;
  --text-muted: #8193a8;
  --radius-lg: 24px;
  --radius-md: 17px;
  --radius-sm: 11px;
  --shadow-glow-teal: 0 22px 64px -28px rgba(73, 217, 195, 0.28);
}

html { scroll-behavior: smooth; scrollbar-gutter: stable; }
body {
  position: relative;
  overflow-x: hidden;
  background-color: var(--bg-void);
  background-image:
    radial-gradient(ellipse 70% 48% at 8% -8%, rgba(45, 212, 191, .16), transparent 68%),
    radial-gradient(ellipse 62% 52% at 94% 12%, rgba(99, 189, 242, .12), transparent 68%),
    linear-gradient(180deg, #07111b 0%, #09131f 50%, #07101a 100%);
}
body::after {
  content: "";
  position: fixed;
  inset: -24%;
  z-index: 0;
  pointer-events: none;
  opacity: .26;
  filter: blur(76px);
  background:
    radial-gradient(ellipse at 23% 31%, rgba(45, 212, 191, .16), transparent 33%),
    radial-gradient(ellipse at 76% 28%, rgba(99, 189, 242, .13), transparent 32%),
    radial-gradient(ellipse at 55% 78%, rgba(169, 149, 245, .11), transparent 34%);
  animation: ohn-aurora-drift 34s ease-in-out infinite alternate;
}
@keyframes ohn-aurora-drift {
  0% { transform: translate3d(-1.5%, -1%, 0) scale(1); }
  50% { transform: translate3d(1.5%, 1%, 0) scale(1.035); }
  100% { transform: translate3d(-.5%, 1.5%, 0) scale(1.015); }
}
#app { position: relative; z-index: 2; min-height: 100vh; }

.container {
  width: min(100%, 1440px);
  max-width: 1440px;
  padding-inline: clamp(18px, 3.2vw, 48px);
}
.section { padding-block: clamp(56px, 6vw, 88px); }

.glass-panel {
  background: linear-gradient(145deg, rgba(19, 35, 52, .88), rgba(11, 22, 35, .84));
  border-color: rgba(153, 190, 211, .16);
  border-radius: var(--radius-lg);
  box-shadow: 0 1px 0 rgba(255,255,255,.045) inset, 0 22px 70px -42px rgba(0,0,0,.85);
  backdrop-filter: blur(22px) saturate(125%);
  -webkit-backdrop-filter: blur(22px) saturate(125%);
}
.glass-panel--hover { transition: transform .28s cubic-bezier(.2,.8,.2,1), border-color .28s ease, box-shadow .28s ease; }
.glass-panel--hover:hover {
  transform: translateY(-4px);
  border-color: rgba(121, 239, 220, .38);
  box-shadow: 0 1px 0 rgba(255,255,255,.06) inset, 0 28px 76px -38px rgba(45,212,191,.22);
}

h1, h2, h3, h4 { letter-spacing: -.025em; }
h1 { text-wrap: balance; }
.section-head h1, .page-head h1, .hero-copy h1 { letter-spacing: -.045em; }
.section-sub { max-width: 780px; line-height: 1.75; }
.eyebrow { font-size: .72rem; letter-spacing: .12em; text-transform: uppercase; }

.btn {
  min-height: 46px;
  padding: 12px 21px;
  border-radius: 14px;
  font-size: .9rem;
  font-weight: 650;
  letter-spacing: .005em;
  transition: transform .2s ease, box-shadow .2s ease, border-color .2s ease, background .2s ease;
}
.btn-primary {
  color: #061a1d;
  background: linear-gradient(115deg, #57e0c8 0%, #63c7ec 58%, #9c91ec 100%);
  box-shadow: 0 10px 28px -18px rgba(73,217,195,.8), 0 1px 0 rgba(255,255,255,.35) inset;
}
.btn-primary:hover { transform: translateY(-2px); box-shadow: 0 16px 34px -18px rgba(73,217,195,.72); }
.btn-ghost { background: rgba(255,255,255,.035); border-color: rgba(153,190,211,.22); }
.btn-ghost:hover { transform: translateY(-1px); border-color: rgba(121,239,220,.48); background: rgba(73,217,195,.07); }
.btn:disabled { opacity: .52; cursor: not-allowed; transform: none; box-shadow: none; }
button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, summary:focus-visible {
  outline: 2px solid var(--teal-soft);
  outline-offset: 3px;
}

input, select, textarea {
  min-height: 46px;
  border-radius: 12px;
  border-color: rgba(153,190,211,.2);
  background: rgba(5, 13, 23, .62);
  color: var(--text-primary);
}
textarea { min-height: 104px; resize: vertical; line-height: 1.6; }
input:hover, select:hover, textarea:hover { border-color: rgba(153,190,211,.34); }
input:focus, select:focus, textarea:focus {
  border-color: rgba(121,239,220,.68);
  box-shadow: 0 0 0 4px rgba(73,217,195,.11);
}
input::placeholder, textarea::placeholder { color: #75899d; }

/* Consistent treatment for high-value interactive modules. */
.result-card, .roadmap-card, .trend-card, .account-card, .form-panel,
.profile-form, .history-panel, .awareness-panel, .guide-grid > section,
.screening-overview, .disclaimer, .empty-state {
  box-shadow: 0 1px 0 rgba(255,255,255,.035) inset, 0 16px 48px -38px rgba(0,0,0,.9);
}
.result-card, .roadmap-card, .trend-card, .guide-grid > section { border-color: rgba(153,190,211,.16); }
.result-card h3, .roadmap-header h2 { letter-spacing: -.015em; }
.factor-tag, .model-signal-list span, .missing-tags span { background: rgba(255,255,255,.025); }
.progress-track { background: rgba(153,190,211,.13); }
.progress-fill { box-shadow: 0 0 16px rgba(73,217,195,.25); }

/* Landing-page atmosphere without distracting from the primary action. */
.landing .hero { position: relative; isolation: isolate; }
.landing .hero::before {
  content: "";
  position: absolute;
  z-index: -1;
  width: min(72vw, 920px);
  height: 520px;
  left: 50%; top: -140px;
  transform: translateX(-50%);
  pointer-events: none;
  background: radial-gradient(ellipse, rgba(45,212,191,.10), rgba(99,189,242,.055) 42%, transparent 72%);
  filter: blur(12px);
}
.landing .hero-panel { border-color: rgba(121,239,220,.2); box-shadow: 0 1px 0 rgba(255,255,255,.06) inset, 0 30px 90px -54px rgba(45,212,191,.34); }
.landing .disease-card { transition: transform .24s ease, border-color .24s ease, background .24s ease; }
.landing .disease-card:hover { transform: translateY(-4px); border-color: rgba(121,239,220,.34); background-color: rgba(20,42,54,.82); }

/* Better information density and responsiveness. */
.results-grid { gap: 18px; }
.result-card { min-height: 300px; }
.guide-grid { gap: 16px; }
.guide-grid > section { min-width: 0; border-radius: 16px; background: linear-gradient(155deg, rgba(22,39,56,.78), rgba(12,24,38,.78)); }
.recorded-measurement-grid > div { min-width: 0; }
.recorded-measurement-grid strong { overflow-wrap: anywhere; }
.screening-explanation { padding-block: 16px; }
.model-signal-list { row-gap: 8px; }
.roadmap-card { border-radius: 20px; }
.trend-card { border-radius: 15px; }

@media (max-width: 900px) {
  .container { padding-inline: 22px; }
  .section { padding-block: 58px; }
}
@media (max-width: 620px) {
  .container { padding-inline: 17px; }
  .section { padding-block: 46px; }
  .btn { min-height: 44px; padding: 11px 16px; }
  .glass-panel { border-radius: 19px; }
  .results-grid { grid-template-columns: repeat(2, minmax(0,1fr)); gap: 12px; }
  .result-card { min-height: 0; padding: 18px 12px; }
}
@media (max-width: 420px) {
  .results-grid { grid-template-columns: 1fr; }
}
@media (prefers-reduced-motion: reduce) {
  body::after, .landing .disease-card { animation: none !important; transition: none !important; }
}
'@

$NavCss = @'
.nav-wrap {
  position: fixed;
  top: 13px;
  left: 50%;
  right: auto;
  z-index: 50;
  width: min(calc(100% - 40px), 1480px);
  min-height: 68px;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 9px 13px 9px 17px;
  border: 1px solid rgba(153,190,211,.17);
  border-radius: 22px;
  background: rgba(8, 19, 30, .78);
  box-shadow: 0 16px 48px -32px rgba(0,0,0,.95), 0 1px 0 rgba(255,255,255,.06) inset;
  backdrop-filter: blur(24px) saturate(145%);
  -webkit-backdrop-filter: blur(24px) saturate(145%);
  transition: top .25s ease, background .25s ease, border-color .25s ease, box-shadow .25s ease;
}
.nav-wrap.scrolled {
  top: 8px;
  background: rgba(7, 17, 27, .91);
  border-color: rgba(121,239,220,.22);
  box-shadow: 0 18px 54px -30px rgba(0,0,0,.95), 0 1px 0 rgba(255,255,255,.055) inset;
}
.brand-link { display:flex; align-items:center; gap:11px; min-width:max-content; }
.brand-mark {
  position:relative;
  width:34px; height:34px; flex:0 0 34px;
  border-radius:12px;
  background: linear-gradient(145deg,#59e2cb 0%,#56bde9 55%,#a18ce9 100%);
  box-shadow: 0 0 0 5px rgba(73,217,195,.075), 0 7px 22px -10px rgba(73,217,195,.8);
}
.brand-mark::before, .brand-mark::after { content:""; position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); background:#08202a; border-radius:2px; }
.brand-mark::before { width:15px; height:4px; }
.brand-mark::after { width:4px; height:15px; }
.brand-text { font-family:var(--font-display); font-weight:800; font-size:1.08rem; letter-spacing:-.035em; color:var(--text-primary); }
.nav-dock {
  display:flex; align-items:center; justify-content:center; gap:4px;
  padding:4px; margin:0 auto;
  border:0; border-radius:15px;
  background:transparent; box-shadow:none; backdrop-filter:none;
}
.nav-item {
  position:relative; padding:10px 14px; border-radius:12px;
  color:#a9bacb; font-size:.82rem; font-weight:550; white-space:nowrap;
  transition:color .2s ease, background .2s ease, transform .2s ease;
}
.nav-item:hover { color:#f4fbff; background:rgba(255,255,255,.055); }
.nav-item.active {
  color:#eafffb;
  background:linear-gradient(135deg,rgba(73,217,195,.15),rgba(99,189,242,.09));
  box-shadow:0 1px 0 rgba(255,255,255,.06) inset;
}
.nav-item.active::after {
  content:""; position:absolute; left:25%; right:25%; bottom:3px; height:2px;
  border-radius:99px; background:linear-gradient(90deg,var(--teal),var(--blue));
  box-shadow:0 0 10px rgba(73,217,195,.45);
}
.nav-actions { display:flex; align-items:center; gap:10px; min-width:max-content; }
.account-link {
  display:inline-flex; align-items:center; min-height:40px; padding:8px 13px;
  border:1px solid rgba(153,190,211,.14); border-radius:12px;
  background:rgba(255,255,255,.025); color:#c5d3df; font-size:.82rem; font-weight:550;
  transition:border-color .2s ease, background .2s ease, color .2s ease;
}
.account-link:hover { color:var(--teal-soft); border-color:rgba(121,239,220,.35); background:rgba(73,217,195,.055); }
.nav-cta { min-height:40px; padding:9px 15px; border-radius:12px; font-size:.82rem; }
.nav-menu-btn {
  display:none; width:42px; height:42px; align-items:center; justify-content:center; flex-direction:column; gap:5px;
  border:1px solid rgba(153,190,211,.2); border-radius:13px; background:rgba(255,255,255,.045);
  transition:background .2s ease,border-color .2s ease;
}
.nav-menu-btn:hover { background:rgba(73,217,195,.08); border-color:rgba(121,239,220,.38); }
.nav-menu-btn span { width:18px; height:2px; background:#e4f2f7; border-radius:3px; transition:transform .2s ease; }
.mobile-menu {
  position:absolute; top:calc(100% + 10px); right:0; left:auto; width:min(320px,calc(100vw - 28px));
  display:flex; flex-direction:column; gap:7px; padding:13px;
  border:1px solid rgba(153,190,211,.2); border-radius:19px;
  background:rgba(9,21,33,.97); box-shadow:0 24px 64px -30px rgba(0,0,0,.95);
  backdrop-filter:blur(24px);
}
.mobile-item { padding:12px 13px; border-radius:11px; color:#b7c7d5; font-size:.9rem; transition:background .2s ease,color .2s ease; }
.mobile-item:hover, .mobile-item.router-link-active { color:#eafffb; background:rgba(73,217,195,.09); }
.mobile-menu .btn { width:100%; }
@media(max-width:1120px) {
  .nav-wrap { width:min(calc(100% - 32px),1480px); }
  .nav-dock, .nav-actions { display:none; }
  .nav-menu-btn { display:flex; }
}
@media(max-width:620px) {
  .nav-wrap { top:9px; width:calc(100% - 20px); min-height:60px; padding:8px 9px 8px 13px; border-radius:18px; }
  .nav-wrap.scrolled { top:6px; }
  .brand-mark { width:31px; height:31px; flex-basis:31px; border-radius:10px; }
  .brand-text { font-size:1rem; }
}
'@

$AppCss = @'
.app-shell { min-height:100vh; display:flex; flex-direction:column; }
.app-shell main { position:relative; flex:1; width:100%; padding:112px 0 0; }
.app-shell main > * { position:relative; }
.demo-banner {
  position:fixed; top:0; left:0; right:0; z-index:70;
  padding:8px 16px; text-align:center; font-size:.76rem; line-height:1.45;
  color:#ffe7ad; background:rgba(99,65,12,.92);
  border-bottom:1px solid rgba(251,191,36,.32); backdrop-filter:blur(12px);
}
@media(max-width:620px) { .app-shell main { padding-top:91px; } }
'@

# Append global design tokens and reusable component refinement.
[System.IO.File]::AppendAllText($MainCss, $GlobalCss, (New-Object System.Text.UTF8Encoding($false)))

# Replace only the scoped styling blocks; preserve all NavBar/App logic and template behavior.
$NavReplacement = "<style scoped>`r`n$NavCss`r`n</style>"
$AppReplacement = "<style scoped>`r`n$AppCss`r`n</style>"
$navContent = $navRegex.Replace($navContent, $NavReplacement, 1)
$appContent = $appRegex.Replace($appContent, $AppReplacement, 1)
[System.IO.File]::WriteAllText($NavFile, $navContent, (New-Object System.Text.UTF8Encoding($false)))
[System.IO.File]::WriteAllText($AppFile, $appContent, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "UX FOUNDATION V1: PASS" -ForegroundColor Green
Write-Host "Updated: main.css, NavBar.vue styles, App.vue shell styles"
Write-Host "Backups:"
$Backups | ForEach-Object { Write-Host "  $_" }

# Verify patch marker and single style blocks before build.
if (-not ([System.IO.File]::ReadAllText($MainCss)).Contains($marker)) { throw "Global style marker missing after patch." }
if ($navRegex.Matches([System.IO.File]::ReadAllText($NavFile)).Count -ne 1) { throw "NavBar style verification failed." }
if ($appRegex.Matches([System.IO.File]::ReadAllText($AppFile)).Count -ne 1) { throw "App shell style verification failed." }

Set-Location $Frontend
Write-Host "`nRunning production build..." -ForegroundColor Cyan
npm run build
if ($LASTEXITCODE -ne 0) { throw "Frontend production build failed. Backups are available above." }
Write-Host "`nFRONTEND UX FOUNDATION BUILD: PASS" -ForegroundColor Green
