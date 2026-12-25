param([string]$Frontend = 'C:\Mir\OneHealthNet\OneHealthNet System\frontend')
$ErrorActionPreference='Stop'
$enc=New-Object System.Text.UTF8Encoding($false)
function ReadU($p){[IO.File]::ReadAllText($p).Replace("`r`n","`n")}
function WriteU($p,$s){[IO.File]::WriteAllText($p,$s,$enc)}
$required=@('src\App.vue','src\components\NavBar.vue','src\views\LandingPage.vue','src\assets\styles\onehealthnet-experience-v5.css','package.json')
foreach($r in $required){if(!(Test-Path (Join-Path $Frontend $r))){throw "Missing required V5 file: $r. No changes made."}}
$cssPath=Join-Path $Frontend 'src\assets\styles\onehealthnet-experience-v5.css'
$navPath=Join-Path $Frontend 'src\components\NavBar.vue'
$appPath=Join-Path $Frontend 'src\App.vue'
$css=ReadU $cssPath; $nav=ReadU $navPath; $app=ReadU $appPath
if($css.Contains('ONEHEALTHNET UX REFINEMENT V6')){throw 'V6 is already installed. No changes made.'}
if(!$app.Contains('ohn-v5-ambient-background')){throw 'App-level Aurora background not found. No changes made.'}
if(!$nav.Contains('class="brand-mark"')){throw 'Expected navigation brand mark not found. No changes made.'}
$logoDir=Join-Path $env:USERPROFILE 'Downloads'
$logo=Get-ChildItem -LiteralPath $logoDir -File | Where-Object { $_.BaseName -like 'OneHealthNet Healthcare Technology Logo*' -and $_.Extension -match '^\.(png|svg|webp|jpg|jpeg)$' } | Select-Object -First 1
$stamp=Get-Date -Format 'yyyyMMdd_HHmmss'; $backup=Join-Path $Frontend "_uiux_v6_backup_$stamp"
New-Item -ItemType Directory -Path $backup | Out-Null
foreach($r in @('src\App.vue','src\components\NavBar.vue','src\assets\styles\onehealthnet-experience-v5.css')){ $dest=Join-Path $backup $r; New-Item -ItemType Directory -Path (Split-Path $dest) -Force | Out-Null; Copy-Item (Join-Path $Frontend $r) $dest }
try {
 if($logo){$assetDir=Join-Path $Frontend 'public\brand'; New-Item -ItemType Directory -Path $assetDir -Force | Out-Null; $logoName='onehealthnet-logo'+$logo.Extension.ToLowerInvariant(); Copy-Item $logo.FullName (Join-Path $assetDir $logoName) -Force
   $nav=$nav.Replace('<span class="brand-mark" aria-hidden="true"><span class="brand-cross"></span></span>',"<img class=`"brand-logo-image`" src=`"/brand/$logoName`" alt=`"OneHealthNet`" />")
   Write-Host "PASS: Installed supplied logo: $($logo.Name)" -ForegroundColor Green
 } else { Write-Warning 'Logo file not found in Downloads; retaining existing brand mark. Expected basename: OneHealthNet Healthcare Technology Logo.' }
 WriteU $navPath $nav
 $override=@'

/* ONEHEALTHNET UX REFINEMENT V6 — sticky navigation, fixed global Aurora, stronger health signal, richer surfaces */
:root { --ohn-v6-nav-height: 78px; }
html { scroll-padding-top: 104px !important; }
/* Keep the Aurora as a true viewport layer behind every route. */
#app, #app .app-shell { min-height:100vh; background:transparent !important; }
#app .app-shell { isolation:isolate; }
#app .ohn-v5-ambient-background { position:fixed !important; inset:0 !important; z-index:0 !important; display:block !important; pointer-events:none !important; }
#app .ohn-v5-ambient-background video { position:absolute !important; inset:0 !important; width:100% !important; height:100% !important; object-fit:cover !important; opacity:.42 !important; filter:saturate(1.18) contrast(1.08) brightness(.72) !important; animation:ohn-v6-aurora-drift 19s ease-in-out infinite alternate !important; }
#app .ohn-v5-ambient-scrim { background:linear-gradient(90deg,rgba(4,13,22,.78),rgba(4,13,22,.56) 50%,rgba(4,13,22,.69)),linear-gradient(0deg,rgba(5,14,23,.76),rgba(5,14,23,.08) 50%,rgba(5,14,23,.42)) !important; }
#app .ohn-v5-ambient-glow { opacity:.25 !important; animation-duration:15s !important; }
#app .app-shell > main, #app .app-shell > .footer, #app .app-shell > .nav-wrap, #app .app-shell > header, #app .app-shell > .demo-banner { position:relative; z-index:2; }
#app .app-shell > main { padding-top:94px !important; }
/* Fixed navigation behaves as sticky across every route and remains above page content. */
#app .nav-wrap { position:fixed !important; top:12px !important; left:50% !important; transform:translateX(-50%) !important; z-index:1000 !important; }
#app .nav-wrap.scrolled { top:7px !important; }
/* Remove the oversized landing-page gap beneath the floating navigation. */
#app .landing-v3 { padding-top:0 !important; margin-top:0 !important; }
#app .landing-v3 .hero-section { min-height:calc(100svh - 88px) !important; padding-top:clamp(18px,3vh,38px) !important; margin-top:0 !important; }
#app .landing-v3 .hero-copy { transform:translateY(-8px); }
/* Keep lower landing sections transparent enough to reveal the moving Aurora. */
#app .landing-v3 .journey-section, #app .landing-v3 .screening-section, #app .landing-v3 .clarity-section, #app .landing-v3 .final-cta-section { background:transparent !important; }
#app .landing-v3 .journey-section::before, #app .landing-v3 .screening-section::before, #app .landing-v3 .clarity-section::before, #app .landing-v3 .final-cta-section::before { opacity:.12 !important; }
/* Heartbeat becomes a prominent visual anchor rather than a tiny caption ornament. */
#app .ohn-v5-hero-signal { width:min(68vw,920px) !important; max-width:920px !important; height:clamp(76px,11vw,142px) !important; gap:20px !important; margin:clamp(18px,3vh,32px) 0 10px !important; opacity:1 !important; }
#app .ohn-v5-hero-signal svg { width:min(56vw,760px) !important; height:clamp(66px,9vw,118px) !important; overflow:visible !important; }
#app .ohn-v5-signal-label { font-size:.66rem !important; color:#a6f5e7 !important; letter-spacing:.16em !important; }
#app .ohn-v5-signal-track { stroke:rgba(119,232,216,.32) !important; stroke-width:2.8 !important; }
#app .ohn-v5-signal-trace { stroke:#72f2dc !important; stroke-width:3.8 !important; stroke-dasharray:110 520 !important; animation:ohn-v5-signal-flow 1.65s linear infinite !important; filter:drop-shadow(0 0 7px rgba(91,255,224,.9)) drop-shadow(0 0 18px rgba(67,206,255,.55)) !important; }
/* Rich, tactile surfaces: glass is reserved for background; functional cards gain color and depth. */
#app .glass-panel, #app .journey-card, #app .screening-card, #app .clarity-card, #app .ohn-v5-metric-card, #app .ohn-v5-result-card, #app .ohn-v5-assessment-main, #app .ohn-v5-prep-main, #app .roadmap-tools {
 background:linear-gradient(145deg,rgba(21,48,67,.94),rgba(10,27,43,.94)) !important;
 border:1px solid rgba(122,218,220,.22) !important;
 box-shadow:0 18px 42px -27px rgba(0,0,0,.92),0 1px 0 rgba(255,255,255,.075) inset,0 10px 26px -22px rgba(62,207,197,.42) !important;
 backdrop-filter:blur(12px) saturate(125%) !important;
 transition:transform .24s ease,box-shadow .24s ease,border-color .24s ease !important;
}
#app .journey-card:hover, #app .screening-card:hover, #app .ohn-v5-metric-card:hover, #app .ohn-v5-result-card:hover { transform:translateY(-5px) perspective(900px) rotateX(1deg); border-color:rgba(111,239,219,.48) !important; box-shadow:0 25px 48px -27px rgba(0,0,0,.96),0 0 25px rgba(67,213,196,.12) !important; }
#app .btn-primary, #app .nav-primary, #app .mobile-register { box-shadow:0 9px 24px -13px rgba(76,226,207,.75),0 1px 0 rgba(255,255,255,.42) inset !important; }
#app .brand-logo-image { display:block; width:auto; height:46px; max-width:220px; object-fit:contain; filter:drop-shadow(0 5px 14px rgba(69,219,199,.22)); }
@keyframes ohn-v6-aurora-drift { 0% { transform:scale(1.02) translate3d(-1.2%,0,0); } 50% { transform:scale(1.10) translate3d(1.5%,-1%,0); } 100% { transform:scale(1.16) translate3d(2.2%,1.2%,0); } }
@media(max-width:760px) {
 #app .app-shell > main { padding-top:82px !important; }
 #app .landing-v3 .hero-section { min-height:auto !important; padding-top:18px !important; }
 #app .ohn-v5-hero-signal { width:100% !important; height:78px !important; gap:9px !important; }
 #app .ohn-v5-hero-signal svg { width:62vw !important; height:70px !important; }
 #app .ohn-v5-signal-label { font-size:.49rem !important; }
 #app .brand-logo-image { height:37px; max-width:175px; }
}
@media(prefers-reduced-motion:reduce) { #app .ohn-v5-ambient-background video { animation:none !important; } #app .ohn-v5-hero-signal .ohn-v5-signal-trace { animation:none !important; } }
'@
 WriteU $cssPath ($css+$override)
 Write-Host 'PASS: Sticky fixed navigation and app-wide Aurora layer' -ForegroundColor Green
 Write-Host 'PASS: Landing hero spacing and transparent lower sections' -ForegroundColor Green
 Write-Host 'PASS: Larger heartbeat signal and faster ambient motion' -ForegroundColor Green
 Write-Host 'PASS: Color-rich dimensional component surfaces' -ForegroundColor Green
 Push-Location $Frontend
 try { npm run build; if($LASTEXITCODE -ne 0){throw "Production build failed with exit code $LASTEXITCODE"} }
 finally { Pop-Location }
 Write-Host "`nONEHEALTHNET UI/UX REFINEMENT V6: COMPLETE" -ForegroundColor Green
 Write-Host "Backup: $backup"
} catch {
 Write-Warning "Patch failed: $($_.Exception.Message). Restoring changed files."
 foreach($r in @('src\App.vue','src\components\NavBar.vue','src\assets\styles\onehealthnet-experience-v5.css')){Copy-Item (Join-Path $backup $r) (Join-Path $Frontend $r) -Force}
 throw
}
