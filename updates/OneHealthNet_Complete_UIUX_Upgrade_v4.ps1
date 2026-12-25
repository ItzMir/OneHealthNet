param(
    [string]$Frontend = "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
)

$ErrorActionPreference = 'Stop'
$LandingFile = Join-Path $Frontend 'src\views\LandingPage.vue'
$NavFile = Join-Path $Frontend 'src\components\NavBar.vue'
$IndexFile = Join-Path $Frontend 'index.html'
$MainJs = Join-Path $Frontend 'src\main.js'
$VideoDirectory = Join-Path $Frontend 'public\videos'
$VideoTarget = Join-Path $VideoDirectory 'onehealthnet-hero.mp4'
$PosterTarget = Join-Path $VideoDirectory 'onehealthnet-hero-poster.jpg'
$UiCssFile = Join-Path $Frontend 'src\assets\styles\onehealthnet-product-ui-v4.css'
$LandingMarker = 'ONEHEALTHNET LANDING HERO V3'
$NavMarker = 'ONEHEALTHNET NAVIGATION V2'
$CssMarker = 'ONEHEALTHNET PRODUCT UI/UX REFINEMENT V4'

foreach ($file in @($LandingFile,$NavFile,$IndexFile,$MainJs,(Join-Path $Frontend 'package.json'))) {
    if (!(Test-Path -LiteralPath $file)) { throw "Required frontend file not found: $file" }
}

$LandingOld = [System.IO.File]::ReadAllText($LandingFile)
$NavOld = [System.IO.File]::ReadAllText($NavFile)
$IndexOld = [System.IO.File]::ReadAllText($IndexFile)
$MainJsOld = [System.IO.File]::ReadAllText($MainJs)

if (Test-Path -LiteralPath $UiCssFile) {
    $existingUiCss = [System.IO.File]::ReadAllText($UiCssFile)
    if ($existingUiCss.Contains($CssMarker)) { throw 'UI/UX Refinement V4 is already installed. No files were changed.' }
    throw "A file already exists at $UiCssFile. Rename it before applying this patch."
}

if (!$LandingOld.Contains($LandingMarker)) {
    if (!(($LandingOld.Contains('ONEHEALTHNET LANDING V2') -or $LandingOld.Contains('fetchDiseases')) -and $LandingOld.Contains('useAuthStore'))) {
        throw 'LandingPage.vue does not match a known OneHealthNet source version. No files were changed.'
    }
}
if (!$NavOld.Contains($NavMarker) -and (!$NavOld.Contains('useAuthStore') -or !$NavOld.Contains('auth.logout'))) {
    throw 'NavBar.vue does not match a known authenticated navigation source. No files were changed.'
}
if (!$IndexOld.Contains('</head>')) { throw 'Could not find closing head tag in index.html.' }
if (!$MainJsOld.Contains('createApp') -or !$MainJsOld.Contains('main.css')) { throw 'main.js import layout is not recognized. No files were changed.' }

# Locate the user-provided Aurora archive. The landscape variant is preferred.
$DefaultAuroraZip = Join-Path $env:USERPROFILE 'Downloads\Aurora-Borealis-Background-Motion-Box.zip'
$AuroraZipPath = Read-Host "Path to your downloaded Aurora ZIP [$DefaultAuroraZip]"
if ([string]::IsNullOrWhiteSpace($AuroraZipPath)) { $AuroraZipPath = $DefaultAuroraZip }
$AuroraZipPath = $AuroraZipPath.Trim('"')
if (!(Test-Path -LiteralPath $AuroraZipPath -PathType Leaf)) {
    throw "Aurora ZIP not found: $AuroraZipPath. Download/copy the archive and rerun this script."
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$Archive = [System.IO.Compression.ZipFile]::OpenRead($AuroraZipPath)
$TempSource = Join-Path $env:TEMP ("ohn_aurora_landscape_" + [guid]::NewGuid().ToString('N') + '.mp4')
try {
    $Entry = $Archive.Entries | Where-Object { $_.FullName -match 'Aurora-Borealis-Background-\[Landscape\]\.mp4$' } | Select-Object -First 1
    if (!$Entry) { throw 'The archive does not contain Aurora-Borealis-Background-[Landscape].mp4.' }
    $InputStream = $Entry.Open()
    $OutputStream = [System.IO.File]::Open($TempSource,[System.IO.FileMode]::CreateNew)
    try { $InputStream.CopyTo($OutputStream) } finally { $OutputStream.Dispose(); $InputStream.Dispose() }
}
finally { $Archive.Dispose() }

$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$FilesToBackup = @($LandingFile,$NavFile,$IndexFile,$MainJs)
$Backups = @{}
foreach ($file in $FilesToBackup) {
    $backup = "$file.uiux_v4_$Stamp.bak"
    Copy-Item -LiteralPath $file -Destination $backup
    $Backups[$file] = $backup
}
if (Test-Path -LiteralPath $VideoTarget) {
    $VideoBackup = "$VideoTarget.uiux_v4_$Stamp.bak"
    Copy-Item -LiteralPath $VideoTarget -Destination $VideoBackup
}
if (Test-Path -LiteralPath $PosterTarget) {
    $PosterBackup = "$PosterTarget.uiux_v4_$Stamp.bak"
    Copy-Item -LiteralPath $PosterTarget -Destination $PosterBackup
}

$Utf8 = New-Object System.Text.UTF8Encoding($false)

$LandingContent = @'
<!-- ONEHEALTHNET LANDING HERO V3 -->
<template>
  <div class="landing-page landing-v3">
    <section class="hero-section" aria-labelledby="landing-title">
      <div class="hero-media" aria-hidden="true">
        <video class="hero-video" autoplay muted loop playsinline preload="metadata" poster="/videos/onehealthnet-hero-poster.jpg" tabindex="-1">
          <source src="/videos/onehealthnet-hero.mp4" type="video/mp4" />
        </video>
        <div class="hero-scrim"></div>
        <div class="hero-light hero-light--teal"></div>
        <div class="hero-light hero-light--blue"></div>
        <div class="hero-grain"></div>
      </div>

      <div class="container hero-content-wrap">
        <div class="hero-copy">
          <div class="hero-eyebrow">
            <span class="eyebrow-pulse" aria-hidden="true"></span>
            BANGLADESH-FIRST <span class="eyebrow-separator">/</span> PATIENT-CENTRED HEALTH
          </div>

          <p class="hero-overline">A more connected way to understand your health</p>
          <h1 id="landing-title">
            Your health story.<br />
            <span class="hero-title-accent">Better understood.</span>
          </h1>
          <p class="hero-description">
            Bring your health information together, explore research-stage screening estimates, and prepare for more informed conversations with healthcare professionals.
          </p>

          <div class="hero-actions">
            <router-link :to="primaryPath" class="btn btn-primary hero-primary">
              {{ primaryLabel }} <ArrowRight :size="18" :stroke-width="2" />
            </router-link>
            <router-link to="/how-it-works" class="btn btn-ghost hero-secondary">
              See how it works <ArrowUpRight :size="17" />
            </router-link>
          </div>

          <div class="hero-proof" aria-label="What OneHealthNet brings together">
            <span><ShieldCheck :size="16" /> Personal health context</span>
            <span><Activity :size="16" /> Screening estimates, not diagnoses</span>
            <span><FileText :size="16" /> Consultation preparation</span>
          </div>
        </div>

        <div class="hero-journey" aria-label="The OneHealthNet journey">
          <div class="hero-journey-intro">
            <span class="journey-label">THE JOURNEY</span>
            <span class="journey-caption">Three connected steps</span>
          </div>
          <div class="hero-journey-step">
            <span class="journey-index">01</span>
            <div><strong>Screen</strong><small>Capture your health context</small></div>
          </div>
          <span class="journey-divider" aria-hidden="true"></span>
          <div class="hero-journey-step">
            <span class="journey-index">02</span>
            <div><strong>Understand</strong><small>Review your estimates</small></div>
          </div>
          <span class="journey-divider" aria-hidden="true"></span>
          <div class="hero-journey-step">
            <span class="journey-index">03</span>
            <div><strong>Prepare</strong><small>Organise a useful visit</small></div>
          </div>
        </div>
      </div>

      <div class="hero-bottom-note"><span></span> BUILT AROUND THE PERSON, NOT JUST THE PREDICTION <span></span></div>
    </section>

    <section class="section journey-section">
      <div class="container">
        <div class="section-heading section-heading--split">
          <div>
            <span class="eyebrow">ONE CONNECTED EXPERIENCE</span>
            <h2>From scattered details to <span class="gradient-text">a clearer conversation.</span></h2>
          </div>
          <p>OneHealthNet is designed to help you organise what you know, understand what the screening model estimates, and bring useful context to a healthcare visit.</p>
        </div>

        <div class="journey-grid">
          <article v-for="step in journeySteps" :key="step.number" class="journey-card glass-panel glass-panel--hover">
            <div class="journey-card-top">
              <span class="journey-icon" :class="step.tone"><component :is="step.icon" :size="21" :stroke-width="1.8" /></span>
              <span class="journey-number">{{ step.number }}</span>
            </div>
            <h3>{{ step.title }}</h3>
            <p>{{ step.description }}</p>
            <router-link :to="step.to" class="journey-link">{{ step.link }} <ArrowUpRight :size="15" /></router-link>
          </article>
        </div>
      </div>
    </section>

    <section class="section screening-section" id="screening-areas">
      <div class="container">
        <div class="section-heading section-heading--split">
          <div>
            <span class="eyebrow">CURRENT MODEL SCOPE</span>
            <h2>Seven areas. <span class="gradient-text">One broader view.</span></h2>
          </div>
          <p>The current research model explores seven chronic-health areas. Its outputs are screening estimates, not confirmed conditions or clinical diagnoses.</p>
        </div>

        <div v-if="loadingDiseases" class="screening-loading glass-panel" role="status">
          <span class="loading-pulse"></span> Loading screening areas…
        </div>
        <div v-else-if="diseases.length" class="screening-grid">
          <article v-for="(disease, index) in diseases" :key="disease.id" class="screening-card glass-panel glass-panel--hover">
            <div class="screening-card-top">
              <span class="screening-icon" :class="`screening-tone-${index % 4}`"><component :is="screeningIcons[index % screeningIcons.length]" :size="19" :stroke-width="1.8" /></span>
              <span class="screening-count">0{{ index + 1 }}</span>
            </div>
            <h3>{{ disease.name }}</h3>
            <p>{{ disease.short_description || 'A research-stage screening area in the current OneHealthNet model.' }}</p>
          </article>
        </div>
        <div v-else class="screening-loading glass-panel" role="status">
          Screening-area descriptions are temporarily unavailable. The assessment experience remains accessible.
        </div>
      </div>
    </section>

    <section class="section clarity-section">
      <div class="container">
        <div class="clarity-card glass-panel">
          <span class="clarity-icon"><ShieldCheck :size="23" /></span>
          <div class="clarity-copy">
            <span class="eyebrow">CLEAR ABOUT ITS ROLE</span>
            <h2>Helpful context. Professional care stays central.</h2>
            <p>OneHealthNet is an educational research prototype. Screening estimates and AI-generated preparation content are not diagnoses, test orders, referrals, prescriptions or treatment plans. Discuss health concerns with a qualified healthcare professional.</p>
          </div>
          <router-link to="/how-it-works" class="clarity-link">Understand the approach <ArrowUpRight :size="16" /></router-link>
        </div>
      </div>
    </section>

    <section class="section final-cta-section">
      <div class="container">
        <div class="final-cta-card">
          <div class="final-cta-copy">
            <span class="eyebrow">START WITH YOUR HEALTH CONTEXT</span>
            <h2>A better-prepared conversation starts with a clearer picture.</h2>
            <p>Bring your recorded information into one place and take the next step in your OneHealthNet journey.</p>
            <div class="final-cta-actions">
              <router-link :to="primaryPath" class="btn btn-primary">{{ primaryLabel }} <ArrowRight :size="17" /></router-link>
              <router-link to="/how-it-works" class="btn btn-ghost">Explore the approach</router-link>
            </div>
          </div>
          <div class="final-cta-mark" aria-hidden="true">
            <span class="cta-ring cta-ring--one"></span>
            <span class="cta-ring cta-ring--two"></span>
            <span class="cta-ring cta-ring--three"></span>
            <span class="cta-core"><HeartPulse :size="30" /></span>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  CalendarCheck2,
  ChartColumnIncreasing,
  ClipboardList,
  Droplet,
  FileText,
  FlaskConical,
  Gauge,
  Heart,
  HeartPulse,
  ShieldCheck,
  Stethoscope,
} from "lucide-vue-next";
import { fetchDiseases } from "../api/client";
import { useAuthStore } from "../store/auth";

const auth = useAuthStore();
const diseases = ref([]);
const loadingDiseases = ref(true);
const primaryPath = computed(() => auth.isAuthenticated ? "/assessment" : "/register");
const primaryLabel = computed(() => auth.isAuthenticated ? "Start a new assessment" : "Create your account");

const journeySteps = [
  { number: "01", title: "Capture your health context", description: "Enter relevant health details in a structured assessment and keep them with your screening history.", link: "Start an assessment", to: "/assessment", icon: ClipboardList, tone: "tone-teal" },
  { number: "02", title: "Review the screening picture", description: "Explore seven research-stage model estimates and the recorded input signals that contributed to each result.", link: "How it works", to: "/how-it-works", icon: Activity, tone: "tone-blue" },
  { number: "03", title: "Prepare for a conversation", description: "Bring together recorded measurements, preparation notes and questions for a healthcare professional.", link: "See the workflow", to: "/how-it-works", icon: CalendarCheck2, tone: "tone-violet" },
];

const screeningIcons = [HeartPulse, Activity, Droplet, ChartColumnIncreasing, Heart, Gauge, FlaskConical];

onMounted(async () => {
  try {
    const result = await fetchDiseases();
    diseases.value = Array.isArray(result) ? result.slice(0, 7) : [];
  } catch {
    diseases.value = [];
  } finally {
    loadingDiseases.value = false;
  }
});
</script>

<style scoped>
.landing-v3 { --landing-ink:#07131f; --landing-muted:#a9bac8; --landing-teal:#70e2d0; color:#eef5f8; overflow:clip; }
.hero-section { position:relative; isolation:isolate; display:flex; align-items:center; min-height:min(850px,calc(100svh - 88px)); margin-top:-88px; padding:clamp(155px,18vh,205px) 0 62px; overflow:hidden; background:radial-gradient(ellipse at 76% 30%,rgba(33,116,126,.34),transparent 52%),linear-gradient(135deg,#071720 0%,#0b1a2b 55%,#11182b 100%); }
.hero-media,.hero-video,.hero-scrim,.hero-light,.hero-grain { position:absolute; inset:0; width:100%; height:100%; pointer-events:none; }
.hero-media { z-index:-1; overflow:hidden; background:radial-gradient(ellipse at 78% 36%,rgba(40,151,142,.32),transparent 45%),linear-gradient(120deg,#071720,#0b1b2a 60%,#10172a); }
.hero-video { object-fit:cover; object-position:center 48%; opacity:.57; filter:saturate(.82) contrast(1.08) brightness(.75); transform:scale(1.025); }
.hero-scrim { background:linear-gradient(90deg,rgba(4,13,22,.94) 0%,rgba(4,13,22,.84) 35%,rgba(4,13,22,.55) 72%,rgba(4,13,22,.48) 100%),linear-gradient(0deg,#08131f 0%,rgba(8,19,31,.15) 24%,rgba(6,15,24,.20) 76%,rgba(6,15,24,.62) 100%); }
.hero-light { width:48vw; height:48vw; inset:auto; border-radius:50%; filter:blur(85px); opacity:.25; mix-blend-mode:screen; }
.hero-light--teal { top:5%; right:-15%; background:radial-gradient(circle,rgba(52,220,195,.52),transparent 68%); animation:hero-light-drift 23s ease-in-out infinite alternate; }
.hero-light--blue { bottom:-46%; right:18%; background:radial-gradient(circle,rgba(69,137,220,.48),transparent 68%); animation:hero-light-drift 29s ease-in-out infinite alternate-reverse; }
.hero-grain { opacity:.10; background-image:url("data:image/svg+xml,%3Csvg viewBox='0 0 180 180' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.88' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.22'/%3E%3C/svg%3E"); mix-blend-mode:soft-light; }
.hero-content-wrap { position:relative; z-index:1; width:min(100%,1440px); margin-inline:auto; }
.hero-copy { max-width:900px; padding:22px 0 42px; }
.hero-eyebrow { display:inline-flex; align-items:center; gap:10px; color:#bad0d8; font:600 .70rem/1.4 var(--font-mono); letter-spacing:.14em; }
.eyebrow-pulse { width:7px; height:7px; flex:0 0 7px; border-radius:50%; background:#70e2d0; box-shadow:0 0 0 5px rgba(112,226,208,.10),0 0 18px rgba(112,226,208,.7); }
.eyebrow-separator { color:#5d7a89; }
.hero-overline { margin:35px 0 13px; color:#83d9ce; font-size:.82rem; font-weight:600; letter-spacing:.035em; }
.hero-copy h1 { max-width:880px; margin:0; color:#f3f7fa; font-family:var(--font-display); font-size:clamp(3.35rem,6.7vw,6.1rem); font-weight:600; line-height:.99; letter-spacing:-.058em; text-wrap:balance; }
.hero-title-accent { color:#80e1d2; background:linear-gradient(100deg,#a9ecdf 0%,#74d8d4 48%,#89b9ed 100%); -webkit-background-clip:text; background-clip:text; -webkit-text-fill-color:transparent; }
.hero-description { max-width:655px; margin:23px 0 0; color:#bdcad4; font-size:clamp(1rem,1.18vw,1.12rem); font-weight:400; line-height:1.82; }
.hero-actions { display:flex; flex-wrap:wrap; gap:12px; margin-top:30px; }
.hero-primary,.hero-secondary { min-height:52px; padding-inline:21px; border-radius:13px; font-size:.87rem; }
.hero-primary { gap:12px; box-shadow:0 12px 32px -20px rgba(79,220,199,.85),0 1px 0 rgba(255,255,255,.28) inset; }
.hero-secondary { gap:10px; color:#e0edf1; background:rgba(9,22,34,.48); border-color:rgba(182,210,222,.27); backdrop-filter:blur(10px); }
.hero-proof { display:flex; flex-wrap:wrap; gap:13px 25px; margin-top:30px; }
.hero-proof span { display:inline-flex; align-items:center; gap:8px; color:#a9bdc9; font-size:.77rem; }
.hero-proof svg { color:#7edbce; }
.hero-journey { position:relative; display:grid; grid-template-columns:1.05fr 1fr 18px 1fr 18px 1fr; align-items:center; gap:18px; max-width:1030px; padding:19px 22px; border:1px solid rgba(177,211,221,.17); border-radius:18px; background:linear-gradient(100deg,rgba(7,21,31,.78),rgba(13,31,46,.58)); box-shadow:0 18px 55px -38px rgba(0,0,0,.8),0 1px 0 rgba(255,255,255,.045) inset; backdrop-filter:blur(16px) saturate(120%); }
.hero-journey-intro { display:flex; flex-direction:column; gap:4px; }
.journey-label { color:#85dfd3; font:600 .65rem var(--font-mono); letter-spacing:.14em; }
.journey-caption { color:#8198a8; font-size:.72rem; }
.hero-journey-step { display:flex; align-items:center; gap:11px; min-width:0; }
.journey-index { color:#72dcca; font:500 .78rem var(--font-mono); }
.hero-journey-step div { display:flex; flex-direction:column; gap:2px; min-width:0; }
.hero-journey-step strong { color:#e8f2f5; font-size:.82rem; font-weight:650; }
.hero-journey-step small { color:#90a5b2; font-size:.68rem; white-space:nowrap; }
.journey-divider { width:1px; height:27px; background:rgba(165,198,211,.18); }
.hero-bottom-note { position:absolute; bottom:17px; left:50%; display:flex; align-items:center; gap:15px; width:max-content; max-width:calc(100% - 32px); transform:translateX(-50%); color:#78909f; font:500 .58rem var(--font-mono); letter-spacing:.15em; text-align:center; }
.hero-bottom-note span { width:34px; height:1px; background:linear-gradient(90deg,transparent,rgba(126,220,208,.35)); }
.hero-bottom-note span:last-child { transform:rotate(180deg); }
.section { position:relative; padding-block:clamp(68px,7vw,104px); }
.journey-section { background:linear-gradient(180deg,rgba(9,20,31,.96),rgba(8,18,29,.96)); }
.section-heading { max-width:760px; margin-bottom:34px; }
.section-heading--split { display:grid; grid-template-columns:minmax(0,1.15fr) minmax(280px,.85fr); align-items:end; gap:clamp(25px,5vw,70px); max-width:none; }
.section-heading h2 { margin:11px 0 0; color:#edf4f7; font-family:var(--font-display); font-size:clamp(2rem,3.7vw,3.15rem); font-weight:600; line-height:1.12; letter-spacing:-.045em; text-wrap:balance; }
.section-heading > p { max-width:490px; margin:0 0 4px; color:#9fb1bf; font-size:.91rem; line-height:1.8; }
.journey-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }
.journey-card { min-width:0; min-height:250px; display:flex; flex-direction:column; padding:24px; border:1px solid rgba(149,183,199,.14); border-radius:19px; background:linear-gradient(145deg,rgba(18,36,51,.78),rgba(10,22,34,.86)); }
.journey-card-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:23px; }
.journey-icon,.screening-icon { width:43px; height:43px; display:grid; place-items:center; border:1px solid rgba(112,218,204,.18); border-radius:14px; color:#79dfd0; background:rgba(73,217,195,.08); }
.tone-blue { color:#83cbed; border-color:rgba(99,189,242,.20); background:rgba(99,189,242,.08); }
.tone-violet { color:#b7a9f5; border-color:rgba(169,149,245,.20); background:rgba(169,149,245,.08); }
.journey-number,.screening-count { color:#6f899a; font:500 .72rem var(--font-mono); }
.journey-card h3 { margin:0 0 9px; color:#e8f1f5; font-size:1rem; font-weight:650; letter-spacing:-.02em; }
.journey-card p { color:#9aafbd; font-size:.83rem; line-height:1.75; }
.journey-link { display:inline-flex; align-items:center; gap:8px; margin-top:auto; padding-top:22px; color:#78dfd0; font-size:.79rem; font-weight:650; }
.journey-link svg { transition:transform .2s ease; }
.journey-link:hover svg { transform:translate(3px,-3px); }
.screening-section { background:#08131f; }
.screening-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:13px; }
.screening-card { min-width:0; min-height:175px; padding:19px; border:1px solid rgba(149,183,199,.13); border-radius:17px; background:linear-gradient(150deg,rgba(18,36,51,.76),rgba(10,22,34,.88)); }
.screening-card-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:17px; }
.screening-tone-1 { color:#83cbed; border-color:rgba(99,189,242,.20); background:rgba(99,189,242,.08); }
.screening-tone-2 { color:#b7a9f5; border-color:rgba(169,149,245,.20); background:rgba(169,149,245,.08); }
.screening-tone-3 { color:#dfbd83; border-color:rgba(223,189,131,.20); background:rgba(223,189,131,.08); }
.screening-card h3 { margin:0 0 8px; color:#e8f1f5; font-size:.91rem; font-weight:650; }
.screening-card p { color:#91a7b6; font-size:.76rem; line-height:1.7; }
.screening-loading { display:flex; align-items:center; gap:11px; min-height:82px; padding:20px; border:1px solid rgba(149,183,199,.14); border-radius:16px; color:#9aafbd; font-size:.84rem; }
.loading-pulse { width:8px; height:8px; border-radius:50%; background:#70e2d0; box-shadow:0 0 0 5px rgba(112,226,208,.10); }
.clarity-section { padding-top:30px; background:#08131f; }
.clarity-card { display:grid; grid-template-columns:50px minmax(0,1fr) auto; align-items:center; gap:20px; padding:clamp(23px,3vw,34px); border:1px solid rgba(112,218,204,.17); border-radius:21px; background:linear-gradient(115deg,rgba(15,43,49,.83),rgba(14,29,44,.91) 60%,rgba(26,27,47,.82)); }
.clarity-icon { width:47px; height:47px; display:grid; place-items:center; border:1px solid rgba(112,218,204,.22); border-radius:14px; color:#7ce0d1; background:rgba(73,217,195,.09); }
.clarity-copy h2 { margin:7px 0 7px; color:#edf4f7; font-family:var(--font-display); font-size:1.22rem; font-weight:650; letter-spacing:-.03em; }
.clarity-copy p { max-width:820px; color:#9db1bf; font-size:.78rem; line-height:1.75; }
.clarity-link { display:inline-flex; align-items:center; gap:7px; color:#79dfd0; font-size:.76rem; font-weight:650; white-space:nowrap; }
.final-cta-section { padding-top:clamp(48px,6vw,78px); padding-bottom:clamp(70px,8vw,110px); background:#08131f; }
.final-cta-card { position:relative; isolation:isolate; display:grid; grid-template-columns:minmax(0,1fr) 230px; align-items:center; gap:30px; min-height:270px; overflow:hidden; padding:clamp(28px,4.8vw,54px); border:1px solid rgba(119,207,202,.19); border-radius:25px; background:linear-gradient(112deg,rgba(17,49,57,.90),rgba(13,31,49,.96) 58%,rgba(29,28,54,.91)); box-shadow:0 24px 75px -48px rgba(46,201,185,.20),0 1px 0 rgba(255,255,255,.05) inset; }
.final-cta-copy { position:relative; z-index:2; max-width:730px; }
.final-cta-copy h2 { margin:12px 0; color:#f0f7fa; font-family:var(--font-display); font-size:clamp(1.9rem,3.4vw,2.8rem); font-weight:600; line-height:1.12; letter-spacing:-.045em; }
.final-cta-copy p { color:#a4b9c7; font-size:.88rem; line-height:1.7; }
.final-cta-actions { display:flex; flex-wrap:wrap; gap:11px; margin-top:22px; }
.final-cta-actions .btn { min-height:46px; font-size:.82rem; }
.final-cta-mark { position:relative; width:200px; height:200px; display:grid; place-items:center; justify-self:center; }
.cta-ring { position:absolute; inset:0; border:1px solid rgba(118,215,205,.23); border-radius:50%; }
.cta-ring--one { animation:cta-orbit 34s linear infinite; }
.cta-ring--two { inset:22px; border-style:dashed; border-color:rgba(114,180,227,.24); animation:cta-orbit 46s linear infinite reverse; }
.cta-ring--three { inset:47px; border-color:rgba(174,157,245,.22); }
.cta-core { width:70px; height:70px; display:grid; place-items:center; border:1px solid rgba(134,228,213,.31); border-radius:22px; color:#82e7d6; background:linear-gradient(145deg,rgba(73,217,195,.18),rgba(99,189,242,.11),rgba(169,149,245,.15)); box-shadow:0 0 48px rgba(73,217,195,.12),0 1px 0 rgba(255,255,255,.07) inset; }
@keyframes hero-light-drift { from { transform:translate3d(-2%,-1%,0) scale(.96); } to { transform:translate3d(3%,2%,0) scale(1.08); } }
@keyframes cta-orbit { to { transform:rotate(360deg); } }
@media (max-width:1100px) { .hero-section { min-height:auto; }.hero-copy { max-width:790px; }.hero-journey { max-width:100%; grid-template-columns:1fr 1fr 14px 1fr 14px 1fr; gap:12px; }.screening-grid { grid-template-columns:repeat(3,minmax(0,1fr)); }.section-heading--split { grid-template-columns:1fr; gap:15px; }.section-heading--split > p { max-width:650px; } }
@media (max-width:760px) { .hero-section { margin-top:-88px; padding-top:150px; padding-bottom:65px; }.hero-video { object-position:61% center; opacity:.47; }.hero-scrim { background:linear-gradient(90deg,rgba(4,13,22,.91),rgba(4,13,22,.72)),linear-gradient(0deg,#08131f,transparent 35%); }.hero-copy { padding:12px 0 30px; }.hero-overline { margin-top:27px; }.hero-copy h1 { font-size:clamp(3rem,10.5vw,4.5rem); }.hero-description { font-size:.97rem; line-height:1.75; }.hero-proof { gap:11px 17px; }.hero-proof span { font-size:.71rem; }.hero-journey { grid-template-columns:1fr; gap:14px; padding:18px; }.hero-journey-intro { padding-bottom:7px; border-bottom:1px solid rgba(165,198,211,.14); }.journey-divider { display:none; }.hero-journey-step { gap:13px; }.hero-journey-step small { white-space:normal; }.hero-bottom-note { font-size:.48rem; letter-spacing:.10em; }.hero-bottom-note span { width:18px; }.journey-grid { grid-template-columns:1fr; }.journey-card { min-height:220px; }.screening-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }.clarity-card { grid-template-columns:44px minmax(0,1fr); gap:13px; }.clarity-icon { width:42px; height:42px; }.clarity-link { grid-column:2; }.final-cta-card { grid-template-columns:1fr; }.final-cta-mark { position:absolute; top:-38px; right:-42px; width:150px; height:150px; opacity:.28; }.final-cta-copy { max-width:100%; } }
@media (max-width:440px) { .hero-copy h1 { font-size:clamp(2.65rem,11.8vw,3.45rem); }.hero-actions { align-items:stretch; flex-direction:column; }.hero-actions .btn { width:100%; }.hero-proof { flex-direction:column; }.screening-grid { grid-template-columns:1fr; }.screening-card { min-height:0; }.hero-bottom-note { bottom:12px; font-size:.42rem; }.hero-bottom-note span { width:10px; }.clarity-card { grid-template-columns:1fr; }.clarity-link { grid-column:1; } }
@media (prefers-reduced-motion: reduce) { .hero-video,.hero-light,.eyebrow-pulse,.cta-ring { animation:none !important; }.hero-video { display:none; }.journey-card,.journey-link svg { transition:none !important; } }
</style>
'@

$NavContent = @'
<!-- ONEHEALTHNET NAVIGATION V2 -->
<template>
  <header class="nav-wrap" :class="{ scrolled }">
    <router-link to="/" class="brand-link" aria-label="OneHealthNet home" @click="menuOpen = false">
      <span class="brand-mark" aria-hidden="true"><span class="brand-cross"></span></span>
      <span class="brand-lockup"><span class="brand-text">OneHealth<span>Net</span></span><small>HEALTH IN CONTEXT</small></span>
    </router-link>

    <nav class="nav-dock" aria-label="Primary navigation">
      <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="nav-item" :class="{ active: isActive(item.to) }">
        <component :is="item.icon" :size="16" :stroke-width="1.8" aria-hidden="true" />
        <span>{{ item.label }}</span>
      </router-link>
    </nav>

    <div class="nav-actions">
      <template v-if="auth.isAuthenticated">
        <router-link to="/assessment" class="nav-primary"><Activity :size="16" /> <span>New assessment</span></router-link>
        <router-link to="/profile" class="account-link" :aria-label="`Open profile for ${displayName}`">
          <span class="account-avatar">{{ initials }}</span><span class="account-name">{{ displayName }}</span>
        </router-link>
        <button class="nav-signout" type="button" :disabled="loggingOut" aria-label="Sign out" title="Sign out" @click="signOut"><LogOut :size="17" /></button>
      </template>
      <template v-else>
        <router-link to="/login" class="nav-login">Sign in</router-link>
        <router-link to="/register" class="nav-primary">Get started <ArrowRight :size="16" /></router-link>
      </template>
    </div>

    <button class="nav-menu-btn" type="button" :aria-expanded="menuOpen" aria-controls="ohn-mobile-navigation" :aria-label="menuOpen ? 'Close navigation menu' : 'Open navigation menu'" @click="menuOpen = !menuOpen">
      <X v-if="menuOpen" :size="20" /><Menu v-else :size="20" />
    </button>

    <Transition name="nav-menu">
      <div v-if="menuOpen" id="ohn-mobile-navigation" class="mobile-menu">
        <div class="mobile-menu-head"><span>Navigate OneHealthNet</span><span class="mobile-menu-caption">YOUR HEALTH SPACE</span></div>
        <router-link v-for="item in navItems" :key="item.to" :to="item.to" class="mobile-item" :class="{ active: isActive(item.to) }" @click="menuOpen = false">
          <component :is="item.icon" :size="18" aria-hidden="true" /><span>{{ item.label }}</span><ArrowRight :size="15" class="mobile-arrow" />
        </router-link>
        <div class="mobile-menu-divider"></div>
        <template v-if="auth.isAuthenticated">
          <router-link to="/profile" class="mobile-item" @click="menuOpen = false"><UserRound :size="18" /><span>My profile</span><ArrowRight :size="15" class="mobile-arrow" /></router-link>
          <router-link to="/settings" class="mobile-item" @click="menuOpen = false"><Settings :size="18" /><span>Settings</span><ArrowRight :size="15" class="mobile-arrow" /></router-link>
          <button class="mobile-signout" type="button" :disabled="loggingOut" @click="signOut"><LogOut :size="17" /> {{ loggingOut ? 'Signing out…' : 'Sign out' }}</button>
        </template>
        <template v-else>
          <router-link to="/login" class="mobile-item" @click="menuOpen = false"><LogIn :size="18" /><span>Sign in</span><ArrowRight :size="15" class="mobile-arrow" /></router-link>
          <router-link to="/register" class="mobile-register" @click="menuOpen = false">Create your account <ArrowRight :size="17" /></router-link>
        </template>
      </div>
    </Transition>
  </header>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { Activity, ArrowRight, ChartColumnIncreasing, ClipboardList, FileText, House, LogIn, LogOut, Menu, Settings, UserRound, X } from "lucide-vue-next";
import { useAuthStore } from "../store/auth";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const menuOpen = ref(false);
const scrolled = ref(false);
const loggingOut = ref(false);

const navItems = computed(() => auth.isAuthenticated
  ? [
      { to: "/", label: "Home", icon: House },
      { to: "/assessment", label: "Assessment", icon: ClipboardList },
      { to: "/progress", label: "Progress", icon: ChartColumnIncreasing },
      { to: "/recommendations", label: "Appointment prep", icon: FileText },
      { to: "/how-it-works", label: "How it works", icon: Activity },
    ]
  : [
      { to: "/", label: "Home", icon: House },
      { to: "/how-it-works", label: "How it works", icon: Activity },
    ]
);

const displayName = computed(() => auth.user?.full_name?.trim().split(/\s+/)[0] || "My account");
const initials = computed(() => {
  const name = auth.user?.full_name?.trim();
  if (!name) return "OH";
  return name.split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase() || "").join("");
});

function isActive(path) { return path === "/" ? route.path === "/" : route.path.startsWith(path); }
function onScroll() { scrolled.value = window.scrollY > 18; }
function onKeydown(event) { if (event.key === "Escape") menuOpen.value = false; }

async function signOut() {
  loggingOut.value = true;
  try { await auth.logout(); }
  catch { auth.clearSession(); }
  finally {
    loggingOut.value = false;
    menuOpen.value = false;
    await router.push("/");
  }
}

onMounted(() => {
  onScroll();
  window.addEventListener("scroll", onScroll, { passive: true });
  document.addEventListener("keydown", onKeydown);
});
onUnmounted(() => {
  window.removeEventListener("scroll", onScroll);
  document.removeEventListener("keydown", onKeydown);
});
watch(() => route.path, () => { menuOpen.value = false; });
</script>

<style scoped>
.nav-wrap { position:fixed; top:13px; left:50%; z-index:80; width:min(calc(100% - 40px),1480px); min-height:70px; transform:translateX(-50%); display:flex; align-items:center; justify-content:space-between; gap:18px; padding:9px 13px 9px 17px; border:1px solid rgba(153,190,211,.17); border-radius:22px; background:rgba(8,19,30,.78); box-shadow:0 16px 48px -32px rgba(0,0,0,.95),0 1px 0 rgba(255,255,255,.06) inset; backdrop-filter:blur(24px) saturate(145%); -webkit-backdrop-filter:blur(24px) saturate(145%); transition:top .24s ease,background .24s ease,border-color .24s ease,box-shadow .24s ease; }
.nav-wrap.scrolled { top:7px; background:rgba(7,17,27,.94); border-color:rgba(121,239,220,.23); box-shadow:0 18px 54px -30px rgba(0,0,0,.96),0 1px 0 rgba(255,255,255,.06) inset; }
.brand-link { display:flex; align-items:center; gap:11px; min-width:max-content; }
.brand-mark { position:relative; width:36px; height:36px; flex:0 0 36px; display:grid; place-items:center; border-radius:12px; background:linear-gradient(145deg,#59e2cb 0%,#56bde9 55%,#a18ce9 100%); box-shadow:0 0 0 5px rgba(73,217,195,.07),0 7px 22px -10px rgba(73,217,195,.8); }
.brand-cross,.brand-cross::after { position:absolute; display:block; content:""; width:16px; height:4px; border-radius:2px; background:#08202a; }.brand-cross::after { width:4px; height:16px; left:6px; top:-6px; }
.brand-lockup { display:flex; flex-direction:column; gap:0; }.brand-text { color:#f1f7fb; font-family:var(--font-display); font-size:1.08rem; font-weight:800; letter-spacing:-.045em; line-height:1.15; }.brand-text span { color:#79dfd0; }.brand-lockup small { margin-top:3px; color:#718a9b; font-size:.52rem; font-weight:700; letter-spacing:.15em; }
.nav-dock { display:flex; align-items:center; justify-content:center; gap:3px; margin:0 auto; padding:4px; border:0; border-radius:15px; background:transparent; box-shadow:none; backdrop-filter:none; }
.nav-item { position:relative; display:inline-flex; align-items:center; justify-content:center; gap:7px; min-height:42px; padding:9px 12px; border-radius:12px; color:#9fb1c1; font-size:.77rem; font-weight:570; white-space:nowrap; transition:color .2s ease,background .2s ease,transform .2s ease; }.nav-item svg { color:#7893a4; transition:color .2s ease; }.nav-item:hover { color:#f3fbfd; background:rgba(255,255,255,.055); }.nav-item:hover svg { color:#7ce0d0; }.nav-item.active { color:#eafffb; background:linear-gradient(135deg,rgba(73,217,195,.15),rgba(99,189,242,.09)); box-shadow:0 1px 0 rgba(255,255,255,.06) inset; }.nav-item.active svg { color:#79e1d0; }
.nav-actions { display:flex; align-items:center; gap:9px; min-width:max-content; }.nav-primary { display:inline-flex; align-items:center; justify-content:center; gap:8px; min-height:41px; padding:9px 14px; border:1px solid rgba(103,222,203,.2); border-radius:12px; color:#06201f; background:linear-gradient(115deg,#69e4cd,#72c9eb 68%,#a597ed); box-shadow:0 8px 23px -17px rgba(73,217,195,.85),0 1px 0 rgba(255,255,255,.35) inset; font-size:.77rem; font-weight:750; white-space:nowrap; transition:transform .2s ease,box-shadow .2s ease; }.nav-primary:hover { transform:translateY(-1px); box-shadow:0 13px 27px -17px rgba(73,217,195,.8); }
.account-link { display:inline-flex; align-items:center; gap:8px; min-height:40px; padding:5px 10px 5px 6px; border:1px solid rgba(153,190,211,.14); border-radius:12px; color:#c5d3df; background:rgba(255,255,255,.025); font-size:.78rem; font-weight:600; transition:border-color .2s ease,background .2s ease; }.account-link:hover { border-color:rgba(121,239,220,.35); background:rgba(73,217,195,.055); }.account-avatar { width:28px; height:28px; display:grid; place-items:center; border-radius:9px; color:#07302d; background:linear-gradient(145deg,#75e6d2,#8abde9); font-size:.65rem; font-weight:800; }.account-name { max-width:92px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }.nav-signout { width:39px; height:39px; display:grid; place-items:center; border:1px solid rgba(153,190,211,.14); border-radius:12px; color:#a5bac8; background:rgba(255,255,255,.025); transition:color .2s ease,border-color .2s ease,background .2s ease; }.nav-signout:hover { color:#ffd0d0; border-color:rgba(248,113,113,.3); background:rgba(248,113,113,.07); }.nav-signout:disabled { opacity:.5; cursor:wait; }.nav-login { padding:9px 12px; color:#b5c4d0; font-size:.82rem; font-weight:600; }.nav-login:hover { color:#79dfd0; }
.nav-menu-btn { display:none; width:43px; height:43px; align-items:center; justify-content:center; border:1px solid rgba(153,190,211,.2); border-radius:13px; color:#e4f2f7; background:rgba(255,255,255,.045); transition:background .2s ease,border-color .2s ease; }.nav-menu-btn:hover { border-color:rgba(121,239,220,.38); background:rgba(73,217,195,.08); }
.mobile-menu { position:absolute; top:calc(100% + 10px); right:0; width:min(360px,calc(100vw - 24px)); display:flex; flex-direction:column; gap:5px; padding:15px; border:1px solid rgba(153,190,211,.2); border-radius:21px; background:rgba(8,20,33,.97); box-shadow:0 24px 64px -30px rgba(0,0,0,.96),0 1px 0 rgba(255,255,255,.055) inset; backdrop-filter:blur(24px); }.mobile-menu-head { display:flex; align-items:center; justify-content:space-between; padding:4px 7px 12px; color:#e2eef3; font-size:.82rem; font-weight:700; }.mobile-menu-caption { color:#698497; font-size:.51rem; letter-spacing:.13em; }.mobile-item { display:flex; align-items:center; gap:12px; min-height:46px; padding:10px 12px; border-radius:12px; color:#b3c3d0; font-size:.87rem; transition:background .2s ease,color .2s ease; }.mobile-item > svg:first-child { color:#82a6b5; }.mobile-item:hover,.mobile-item.active { color:#edfffb; background:rgba(73,217,195,.09); }.mobile-item.active > svg:first-child { color:#79dfd0; }.mobile-arrow { margin-left:auto; color:#698496; }.mobile-menu-divider { height:1px; margin:7px 3px; background:rgba(153,190,211,.12); }.mobile-signout { display:flex; align-items:center; gap:10px; min-height:44px; padding:10px 12px; border:1px solid rgba(248,113,113,.16); border-radius:12px; color:#e8b5b5; background:rgba(248,113,113,.055); text-align:left; }.mobile-register { display:flex; align-items:center; justify-content:space-between; min-height:45px; padding:10px 13px; border-radius:12px; color:#06201f; background:linear-gradient(115deg,#69e4cd,#72c9eb 68%,#a597ed); font-size:.84rem; font-weight:750; }
.nav-menu-enter-active,.nav-menu-leave-active { transition:opacity .17s ease,transform .17s ease; }.nav-menu-enter-from,.nav-menu-leave-to { opacity:0; transform:translateY(-7px); }
@media(max-width:1240px) { .nav-wrap { width:min(calc(100% - 32px),1480px); }.nav-dock { gap:1px; }.nav-item { gap:5px; padding-inline:9px; font-size:.72rem; }.brand-lockup small { display:none; } }
@media(max-width:1080px) { .nav-wrap { width:min(calc(100% - 28px),1480px); }.nav-dock,.nav-actions { display:none; }.nav-menu-btn { display:inline-flex; } }
@media(max-width:620px) { .nav-wrap { top:9px; width:calc(100% - 20px); min-height:61px; padding:8px 9px 8px 13px; border-radius:18px; }.nav-wrap.scrolled { top:6px; }.brand-mark { width:32px; height:32px; flex-basis:32px; border-radius:10px; }.brand-text { font-size:1rem; }.mobile-menu { width:min(360px,calc(100vw - 20px)); } }
@media(prefers-reduced-motion:reduce) { .nav-wrap,.nav-item,.nav-primary,.nav-menu-enter-active,.nav-menu-leave-active { transition:none !important; } }
</style>
'@

$UiCssContent = @'
/* ONEHEALTHNET PRODUCT UI/UX REFINEMENT V4
   Global presentation layer only: no API, store, route, assessment, or model logic changes. */
:root {
  --font-display: "Manrope", "DM Sans", system-ui, sans-serif;
  --font-body: "DM Sans", "Segoe UI", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, monospace;
  --bg-void: #06111b;
  --bg-void-2: #0a1a27;
  --bg-panel: rgba(14, 29, 44, .82);
  --bg-panel-solid: #102336;
  --border-glass: rgba(155, 190, 207, .15);
  --border-glass-strong: rgba(112, 224, 207, .34);
  --teal: #4bd8c2;
  --teal-soft: #82ead8;
  --blue: #78c9ef;
  --violet: #a99cf0;
  --text-primary: #eff6f8;
  --text-secondary: #b2c3ce;
  --text-muted: #8298a7;
  --radius-lg: 22px;
  --radius-md: 16px;
  --radius-sm: 11px;
  --content-width: 1360px;
  color-scheme: dark;
}

html { scroll-behavior: smooth; scrollbar-gutter: stable; }
body {
  min-width: 320px;
  overflow-x: hidden;
  color: var(--text-primary);
  background: #06111b;
  font-family: var(--font-body);
  font-size: 15px;
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
body::after {
  content: "";
  position: fixed;
  z-index: 0;
  inset: -28%;
  pointer-events: none;
  opacity: .24;
  filter: blur(88px);
  background:
    radial-gradient(ellipse at 18% 28%, rgba(50, 191, 176, .18), transparent 32%),
    radial-gradient(ellipse at 78% 26%, rgba(74, 143, 194, .16), transparent 31%),
    radial-gradient(ellipse at 59% 78%, rgba(139, 123, 208, .12), transparent 34%);
  animation: ohn-v4-aurora 42s ease-in-out infinite alternate;
}
@keyframes ohn-v4-aurora {
  from { transform: translate3d(-1.4%, -1%, 0) scale(1); }
  to { transform: translate3d(1.7%, 1.2%, 0) scale(1.045); }
}
#app { position: relative; z-index: 1; min-height: 100vh; isolation: isolate; }
.app-shell { min-height: 100vh; display: flex; flex-direction: column; }
.app-shell main { position: relative; flex: 1; width: 100%; padding: 112px 0 0; }
.app-shell main > * { position: relative; }

#app .container { width: min(100%, var(--content-width)); max-width: var(--content-width); margin-inline: auto; padding-inline: clamp(20px, 3.2vw, 48px); }
#app .section { padding-block: clamp(54px, 6vw, 88px); }
#app h1, #app h2, #app h3, #app h4 { font-family: var(--font-display); letter-spacing: -.035em; text-wrap: pretty; }
#app h1 { font-weight: 750; line-height: 1.08; }
#app h2 { font-weight: 700; line-height: 1.16; }
#app h3, #app h4 { font-weight: 650; line-height: 1.28; }
#app p { line-height: 1.72; }
#app a { text-underline-offset: 4px; }
#app button, #app input, #app select, #app textarea { font: inherit; }
#app :focus-visible { outline: 2px solid var(--teal-soft); outline-offset: 3px; }
#app .eyebrow { color: var(--teal-soft); font-family: var(--font-mono); font-size: .68rem; font-weight: 600; letter-spacing: .13em; text-transform: uppercase; }
#app .section-head, #app .page-head { max-width: 780px; margin: 0 0 30px; }
#app .section-head h1, #app .page-head h1 { margin: 10px 0 12px; font-size: clamp(2rem, 3.8vw, 3.15rem); }
#app .section-sub, #app .page-head p { max-width: 760px; color: var(--text-secondary); font-size: .96rem; line-height: 1.8; }

/* Shared surfaces and controls */
#app .glass-panel {
  border: 1px solid var(--border-glass);
  border-radius: var(--radius-lg);
  background: linear-gradient(150deg, rgba(19, 39, 56, .87), rgba(9, 23, 37, .88));
  box-shadow: 0 1px 0 rgba(255,255,255,.045) inset, 0 22px 64px -42px rgba(0,0,0,.9);
  backdrop-filter: blur(18px) saturate(125%);
  -webkit-backdrop-filter: blur(18px) saturate(125%);
}
#app .glass-panel--hover { transition: transform .24s ease, border-color .24s ease, box-shadow .24s ease; }
#app .glass-panel--hover:hover { transform: translateY(-3px); border-color: rgba(130,234,216,.32); box-shadow: 0 1px 0 rgba(255,255,255,.06) inset, 0 25px 66px -40px rgba(45,190,173,.2); }
#app .btn { min-height: 45px; padding: 11px 19px; border-radius: 13px; font-size: .86rem; font-weight: 700; letter-spacing: .005em; transition: transform .18s ease, box-shadow .18s ease, background .18s ease, border-color .18s ease; }
#app .btn-primary { color: #06201f; border: 1px solid rgba(126,241,220,.32); background: linear-gradient(115deg,#65dfca 0%,#73c5e9 65%,#a79aec 100%); box-shadow: 0 10px 26px -18px rgba(73,217,195,.8), 0 1px 0 rgba(255,255,255,.35) inset; }
#app .btn-primary:hover { transform: translateY(-2px); box-shadow: 0 15px 32px -18px rgba(73,217,195,.74); }
#app .btn-ghost { color: var(--text-primary); border: 1px solid rgba(155,190,207,.23); background: rgba(255,255,255,.035); }
#app .btn-ghost:hover { border-color: rgba(130,234,216,.45); background: rgba(73,217,195,.07); transform: translateY(-1px); }
#app button:disabled, #app .btn:disabled { opacity: .54; cursor: not-allowed; transform: none; }
#app input, #app select, #app textarea {
  width: 100%; min-height: 45px; padding: 10px 13px; color: var(--text-primary);
  border: 1px solid rgba(155,190,207,.2); border-radius: 11px; background: rgba(5,14,24,.68);
  transition: border-color .18s ease, box-shadow .18s ease, background .18s ease;
}
#app textarea { min-height: 108px; resize: vertical; line-height: 1.65; }
#app input::placeholder, #app textarea::placeholder { color: #708797; }
#app input:hover, #app select:hover, #app textarea:hover { border-color: rgba(155,190,207,.34); }
#app input:focus, #app select:focus, #app textarea:focus { outline: none; border-color: rgba(130,234,216,.72); background: rgba(7,19,30,.9); box-shadow: 0 0 0 4px rgba(73,217,195,.10); }
#app input[type="checkbox"], #app input[type="radio"] { width: 18px; min-height: 18px; height: 18px; accent-color: var(--teal); }
#app label { color: var(--text-secondary); }
#app .error, #app .error-text, #app .form-error, #app .error-note { color: #ffaaa8; }
#app .success, #app .saved { color: #85e8bd; }
#app .warning, #app .review-warning { color: #f4cd83; }

/* Assessment: clear hierarchy and focused form workflow */
#app .assessment-inner { width: min(100%, 1120px); }
#app .progress-row { display: grid; grid-template-columns: auto minmax(130px, 1fr); align-items: center; gap: 22px; margin: 0 0 18px; }
#app .progress-track { height: 7px; overflow: hidden; border-radius: 999px; background: rgba(155,190,207,.14); }
#app .progress-fill { height: 100%; border-radius: inherit; background: linear-gradient(90deg,#54d9c2,#72c7eb,#a69bec); box-shadow: 0 0 18px rgba(73,217,195,.28); transition: width .35s ease; }
#app .steps-nav { display: flex; gap: 8px; overflow-x: auto; padding: 4px 2px 13px; margin-bottom: 15px; scrollbar-width: thin; }
#app .step-pill { flex: 0 0 auto; min-height: 38px; padding: 8px 13px; border: 1px solid rgba(155,190,207,.15); border-radius: 999px; color: #9fb3c0; background: rgba(255,255,255,.025); font-size: .75rem; font-weight: 650; transition: .18s ease; }
#app .step-pill.active { color: #eafffb; border-color: rgba(130,234,216,.4); background: rgba(73,217,195,.12); }
#app .step-pill.done { color: #8fe1cc; border-color: rgba(130,234,216,.22); }
#app .form-panel { padding: clamp(22px, 3.2vw, 36px); border-radius: 22px; }
#app .form-panel > h2 { margin: 0 0 7px; font-size: clamp(1.35rem,2.2vw,1.8rem); }
#app .step-desc { margin-bottom: 25px; color: var(--text-secondary); font-size: .9rem; }
#app .field-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 18px 16px; }
#app .field { display: flex; min-width: 0; flex-direction: column; gap: 7px; }
#app .field label { font-size: .8rem; font-weight: 650; }
#app .field .hint, #app .hint { color: var(--text-muted); font-size: .72rem; }
#app .applied-note { margin: 0 0 14px; padding: 12px 15px; border: 1px solid rgba(73,217,195,.2); border-radius: 12px; color: #9be4d4; background: rgba(73,217,195,.07); font-size: .82rem; }
#app .history-section { margin-top: 28px; padding-top: 25px; border-top: 1px solid rgba(155,190,207,.13); }
#app .history-section > h3 { margin-bottom: 8px; font-size: 1.15rem; }
#app .history-intro { margin-bottom: 22px; font-size: .85rem; }
#app .history-group { margin: 17px 0; padding: 19px; border: 1px solid rgba(155,190,207,.13); border-radius: 15px; background: rgba(255,255,255,.018); }
#app .history-group h4 { margin-bottom: 5px; color: #e4eff4; font-size: .91rem; }
#app .history-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 12px; margin-top: 13px; }
#app .history-field { display: grid; gap: 7px; min-width: 0; font-size: .78rem; }
#app .block-label { display: block; margin: 17px 0 8px; font-size: .82rem; font-weight: 650; }
#app .consent-panel { margin-top: 24px; padding: 20px; border: 1px solid rgba(130,234,216,.2); border-radius: 15px; background: linear-gradient(135deg,rgba(45,131,126,.11),rgba(42,74,108,.10)); }
#app .consent-panel h3 { margin-bottom: 7px; font-size: .98rem; }
#app .consent-panel p { font-size: .8rem; }
#app .consent-check { display: flex; align-items: flex-start; gap: 10px; margin-top: 14px; font-size: .78rem; }
#app .consent-check input { flex: 0 0 auto; margin-top: 3px; }
#app .form-actions { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-top: 26px; }
#app .medication-list { margin: 14px 0 0; padding: 0; list-style: none; }
#app .medication-list li { display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 12px 0; border-bottom: 1px solid rgba(155,190,207,.12); }
#app .warning { color: #efc77d; }

/* Results and disease detail */
#app .results-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 18px; }
#app .result-card { height: 100%; min-height: 305px; padding: 24px 20px; border-radius: 19px; }
#app .result-card h3 { font-size: 1rem; }
#app .factor-tags { gap: 7px; }
#app .factor-tag { padding: 5px 9px; border: 1px solid rgba(155,190,207,.17); border-radius: 999px; color: #a9bdc9; background: rgba(255,255,255,.025); font-size: .68rem; }
#app .next-steps-btn { min-height: 40px; padding-top: 12px; border-top-color: rgba(155,190,207,.14); font-weight: 650; }
#app .disclaimer { margin-top: 26px; padding: 17px 20px; border-radius: 15px; }
#app .detail-inner { width: min(100%, 1240px); }
#app .detail-header { margin-bottom: 26px; }
#app .detail-header h1 { font-size: clamp(2rem,3.6vw,3rem); }
#app .detail-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 18px; }
#app .detail-grid .panel { min-width: 0; padding: 23px; border: 1px solid var(--border-glass); border-radius: 18px; background: linear-gradient(150deg,rgba(19,39,56,.84),rgba(9,23,37,.88)); }
#app .detail-grid .panel h2 { margin-bottom: 13px; font-size: 1.08rem; }
#app .attribution-row { padding: 12px 0; border-bottom: 1px solid rgba(155,190,207,.12); }
#app .explanation-method, #app .review-note, #app .trigger-note { border-radius: 14px; }

/* Progress and personal health journey */
#app .roadmap-tools { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 17px; margin-bottom: 22px; padding: 21px 23px; border: 1px solid var(--border-glass); border-radius: 18px; background: linear-gradient(145deg,rgba(19,39,56,.75),rgba(9,23,37,.78)); }
#app .roadmap-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 17px; }
#app .roadmap-card { min-width: 0; padding: 21px; border-radius: 19px; background: linear-gradient(150deg,rgba(19,39,56,.84),rgba(9,23,37,.9)); }
#app .roadmap-header { display: flex; justify-content: space-between; gap: 13px; }
#app .roadmap-header h2 { font-size: 1.03rem; }
#app .roadmap-progress { margin: 16px 0; }
#app .task-group { margin-top: 18px; }
#app .task-row { padding: 10px 0; border-bottom: 1px solid rgba(155,190,207,.10); }
#app .trend-grid { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 13px; }
#app .trend-card { min-width: 0; padding: 17px; border: 1px solid var(--border-glass); border-radius: 16px; background: rgba(14,29,44,.74); }
#app .history-panel, #app .awareness-panel { padding: 23px; border: 1px solid var(--border-glass); border-radius: 18px; background: rgba(14,29,44,.76); }
#app .history-list li { border-bottom: 1px solid rgba(155,190,207,.12); }

/* Appointment preparation: doctor-conversation workspace */
#app .prep-guide { overflow: hidden; border: 1px solid rgba(155,190,207,.17); border-radius: 23px; background: linear-gradient(155deg,rgba(17,36,53,.9),rgba(8,20,33,.93)); box-shadow: 0 25px 70px -48px rgba(0,0,0,.9); }
#app .guide-heading { padding: clamp(22px,3.2vw,34px); border-bottom: 1px solid rgba(155,190,207,.13); background: linear-gradient(110deg,rgba(43,123,121,.13),rgba(45,82,123,.10),transparent); }
#app .guide-heading h2 { margin: 8px 0 9px; font-size: clamp(1.35rem,2.3vw,1.8rem); }
#app .guide-disclaimer, #app .guide-status { padding: 11px 14px; border-radius: 12px; font-size: .77rem; }
#app .screening-overview { margin: 19px; padding: 21px; border: 1px solid rgba(155,190,207,.14); border-radius: 17px; background: rgba(255,255,255,.02); }
#app .screening-overview > h3 { margin-bottom: 7px; font-size: 1.06rem; }
#app .recorded-measurements { margin: 16px 0; border-radius: 13px; background: rgba(255,255,255,.025); }
#app .recorded-measurements summary { padding: 13px 15px; font-size: .82rem; font-weight: 700; cursor: pointer; }
#app .recorded-measurement-grid { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 10px; padding: 0 14px 14px; }
#app .recorded-measurement-grid > div { padding: 12px; border: 1px solid rgba(155,190,207,.12); border-radius: 11px; background: rgba(4,14,23,.42); }
#app .recorded-measurement-grid span { display: block; color: var(--text-muted); font-size: .69rem; }
#app .recorded-measurement-grid strong { display: block; margin-top: 5px; color: #e7f3f6; font-size: .87rem; overflow-wrap: anywhere; }
#app .screening-explanation { padding: 17px 0; border-top: 1px solid rgba(155,190,207,.12); }
#app .screening-explanation-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; }
#app .screening-explanation-head strong { color: #eaf5f7; font-size: .91rem; }
#app .screening-explanation-head span { font-size: .78rem; font-weight: 700; white-space: nowrap; }
#app .screening-explanation > p { margin: 8px 0 10px; font-size: .82rem; }
#app .model-signal-list { display: flex; flex-wrap: wrap; gap: 7px; }
#app .model-signal-list span { padding: 5px 9px; border: 1px solid rgba(155,190,207,.13); border-radius: 999px; color: #9db4c2; background: rgba(255,255,255,.025); font-size: .66rem; }
#app .guide-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 14px; padding: 0 19px 20px; }
#app .guide-grid > section { min-width: 0; padding: 18px; border: 1px solid rgba(155,190,207,.14); border-radius: 16px; background: linear-gradient(150deg,rgba(22,41,58,.72),rgba(10,23,37,.78)); }
#app .guide-grid h3, #app .missing-info h3 { margin-bottom: 12px; color: #e7f2f6; font-size: .91rem; }
#app .guide-grid ul { margin: 0; padding-left: 17px; }
#app .guide-grid li { margin: 8px 0; color: #b2c3ce; font-size: .76rem; line-height: 1.65; }
#app .missing-info { margin: 0 19px 20px; padding: 18px; border: 1px solid rgba(226,183,104,.17); border-radius: 15px; background: rgba(226,183,104,.045); }
#app .missing-tags { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 10px; }
#app .missing-tags span { padding: 5px 9px; border: 1px solid rgba(226,183,104,.16); border-radius: 999px; color: #e5c68d; background: rgba(226,183,104,.05); font-size: .68rem; }
#app .evidence-section { padding: 24px 0; }
#app .evidence-heading { margin-bottom: 17px; }
#app .evidence-heading h2 { font-size: 1.25rem; }
#app .guidance-list { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 14px; }
#app .guidance-card { min-width: 0; padding: 18px; border: 1px solid var(--border-glass); border-radius: 16px; background: rgba(14,29,44,.72); }

/* Account, profile and settings */
#app .account-page { min-height: calc(100vh - 150px); display: grid; place-items: center; padding: 42px 20px 70px; }
#app .account-wrap { width: min(100%, 980px); display: grid; grid-template-columns: minmax(0,1fr) minmax(340px,.9fr); align-items: center; gap: clamp(28px,5vw,65px); }
#app .account-intro h1 { font-size: clamp(2.1rem,4vw,3.25rem); line-height: 1.08; }
#app .account-intro p { max-width: 480px; }
#app .account-card { padding: clamp(23px,3vw,34px); border: 1px solid var(--border-glass); border-radius: 21px; background: linear-gradient(150deg,rgba(19,39,56,.9),rgba(8,21,34,.93)); box-shadow: 0 25px 65px -45px rgba(0,0,0,.9); }
#app .account-card h2 { font-size: 1.35rem; }
#app .form-stack { display: flex; flex-direction: column; gap: 15px; }
#app .submit-btn { width: 100%; min-height: 47px; border: 0; border-radius: 12px; color: #06201f; background: linear-gradient(115deg,#65dfca,#73c5e9 65%,#a79aec); font-weight: 750; }
#app .form-links { display: flex; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
#app .profile-wrap, #app .settings-wrap { width: min(100%, 1180px); margin-inline: auto; }
#app .profile-grid { display: grid; grid-template-columns: minmax(230px,.72fr) minmax(0,1.5fr); gap: 19px; }
#app .account-side, #app .profile-form, #app .settings-card { min-width: 0; padding: 23px; border: 1px solid var(--border-glass); border-radius: 18px; background: linear-gradient(150deg,rgba(19,39,56,.83),rgba(9,23,37,.88)); }
#app .settings-grid { display: grid; grid-template-columns: 1.2fr .8fr; gap: 18px; }
#app .form-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 15px; }
#app .field.full { grid-column: 1 / -1; }
#app .field-row, #app .toggle-row { gap: 14px; border-bottom-color: rgba(155,190,207,.12); }
#app .privacy-note { max-width: 950px; margin: 20px auto 0; color: var(--text-muted); font-size: .77rem; }

/* Informational, research and assistant pages */
#app .page .content { width: min(100%, 1040px); }
#app .page .hero { max-width: 820px; margin-bottom: 34px; }
#app .page .hero h1 { font-size: clamp(2.2rem,4.3vw,3.4rem); }
#app .steps { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 15px; }
#app .step { min-width: 0; padding: 22px; border-radius: 17px; }
#app .notice { padding: 17px 19px; border-radius: 14px; }
#app .docs-page { width: min(100%, 1200px); margin-inline: auto; }
#app .docs-hero { padding: 20px 0 34px; }
#app .doc-section, #app .chart-panel, #app .table-panel, #app .method-card { border: 1px solid var(--border-glass); border-radius: 17px; background: rgba(14,29,44,.75); }
#app .doc-section { padding: 22px; margin: 16px 0; }
#app .stats { display: grid; grid-template-columns: repeat(4,minmax(0,1fr)); gap: 12px; }
#app .stats article { padding: 16px; border: 1px solid var(--border-glass); border-radius: 14px; background: rgba(14,29,44,.7); }
#app .metrics-wrap { overflow-x: auto; }
#app table { width: 100%; border-collapse: collapse; }
#app th, #app td { padding: 12px 14px; border-bottom: 1px solid rgba(155,190,207,.12); text-align: left; }
#app th { color: #c5d7df; background: rgba(73,217,195,.06); font-size: .75rem; }
#app td { color: #aebfca; font-size: .8rem; }
#app tbody tr:hover { background: rgba(255,255,255,.025); }
#app .assistant-panel { border: 1px solid var(--border-glass); border-radius: 20px; background: linear-gradient(150deg,rgba(18,38,55,.88),rgba(8,21,34,.92)); }
#app .conversation { border-radius: 15px; }
#app .message { border-radius: 15px; }
#app .composer { border: 1px solid rgba(155,190,207,.18); border-radius: 15px; background: rgba(5,14,24,.65); }
#app .composer textarea { border: 0; background: transparent; box-shadow: none; }

/* Shared footer and overlays */
#app .footer { margin-top: 64px; padding-top: 45px; border-top: 1px solid rgba(155,190,207,.13); background: linear-gradient(180deg,rgba(7,18,29,0),rgba(7,18,29,.52)); }
#app .footer-grid { gap: 26px; }
#app .footer-col a { transition: color .18s ease, transform .18s ease; }
#app .footer-col a:hover { transform: translateX(2px); }
#app .workflow-backdrop, #app .panel-backdrop { backdrop-filter: blur(9px); -webkit-backdrop-filter: blur(9px); }
#app .workflow-modal, #app .panel { border: 1px solid rgba(155,190,207,.2); border-radius: 21px; background: #0b1b2a; box-shadow: 0 30px 100px rgba(0,0,0,.55); }
#app .demo-banner { z-index: 100; border-bottom: 1px solid rgba(251,191,36,.28); backdrop-filter: blur(14px); }

@media (max-width: 1080px) {
  #app .results-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .trend-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .recorded-measurement-grid { grid-template-columns: repeat(3,minmax(0,1fr)); }
  #app .guide-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .account-wrap { grid-template-columns: minmax(0,1fr) minmax(320px,.9fr); }
}
@media (max-width: 780px) {
  .app-shell main { padding-top: 94px; }
  #app .container { padding-inline: 21px; }
  #app .section { padding-block: 52px; }
  #app .field-grid, #app .history-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .detail-grid, #app .roadmap-grid, #app .settings-grid, #app .profile-grid { grid-template-columns: 1fr; }
  #app .account-wrap { grid-template-columns: 1fr; max-width: 560px; }
  #app .account-intro { text-align: center; }
  #app .account-intro p { margin-inline: auto; }
  #app .guide-grid { grid-template-columns: 1fr 1fr; }
  #app .guidance-list { grid-template-columns: 1fr; }
  #app .steps { grid-template-columns: 1fr; }
  #app .stats { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .clarity-card { grid-template-columns: 48px minmax(0,1fr); }
}
@media (max-width: 560px) {
  .app-shell main { padding-top: 88px; }
  #app .container { padding-inline: 16px; }
  #app .section { padding-block: 42px; }
  #app .btn { width: 100%; }
  #app .progress-row { grid-template-columns: 1fr; gap: 9px; }
  #app .field-grid, #app .history-grid, #app .form-grid { grid-template-columns: 1fr; }
  #app .results-grid { grid-template-columns: 1fr; }
  #app .result-card { min-height: 0; }
  #app .guide-grid { grid-template-columns: 1fr; padding-inline: 13px; }
  #app .screening-overview { margin: 13px; padding: 15px; }
  #app .recorded-measurement-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .missing-info { margin-inline: 13px; }
  #app .form-panel, #app .account-card, #app .profile-form, #app .settings-card { padding: 18px; }
  #app .history-group { padding: 14px; }
  #app .form-actions { flex-direction: column-reverse; }
  #app .stats, #app .trend-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  #app .footer-grid { grid-template-columns: 1fr; }
  #app .page .hero h1, #app .section-head h1, #app .page-head h1 { font-size: 2.15rem; }
  #app .disclaimer { align-items: flex-start; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  body::after { animation: none !important; }
  #app *, #app *::before, #app *::after { scroll-behavior: auto !important; animation-duration: .001ms !important; animation-iteration-count: 1 !important; transition-duration: .001ms !important; }
}

'@

$FontLink = '<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet" />'
$FontLink = '<link rel="preconnect" href="https://fonts.googleapis.com" />' + "`r`n    " + '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />' + "`r`n    " + $FontLink

try {
    New-Item -ItemType Directory -Path $VideoDirectory -Force | Out-Null

    # Prefer a locally optimized, silent 1080p MP4 when FFmpeg is available.
    $Ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
    if ($Ffmpeg) {
        Write-Host 'Optimizing Aurora video to silent 1080p H.264...' -ForegroundColor Cyan
        $FfmpegOut = Join-Path $env:TEMP ("ohn_ffmpeg_" + [guid]::NewGuid().ToString('N') + '.out.txt')
        $FfmpegErr = Join-Path $env:TEMP ("ohn_ffmpeg_" + [guid]::NewGuid().ToString('N') + '.err.txt')
        $EncodeArgs = '-y -i "{0}" -vf "scale=w=min(1920\,iw):h=-2" -r 30 -an -c:v libx264 -preset medium -crf 25 -pix_fmt yuv420p -movflags +faststart "{1}"' -f $TempSource,$VideoTarget
        $EncodeProcess = Start-Process -FilePath $Ffmpeg.Source -ArgumentList $EncodeArgs -WorkingDirectory $env:TEMP -Wait -PassThru -NoNewWindow -RedirectStandardOutput $FfmpegOut -RedirectStandardError $FfmpegErr
        if ($EncodeProcess.ExitCode -ne 0 -or !(Test-Path -LiteralPath $VideoTarget)) {
            $FfmpegDetails = if (Test-Path $FfmpegErr) { Get-Content $FfmpegErr -Raw } else { 'No FFmpeg error log was created.' }
            throw "FFmpeg could not optimize the Aurora video. Exit code: $($EncodeProcess.ExitCode). $FfmpegDetails"
        }
        $PosterArgs = '-y -ss 2 -i "{0}" -frames:v 1 -q:v 3 "{1}"' -f $VideoTarget,$PosterTarget
        $PosterProcess = Start-Process -FilePath $Ffmpeg.Source -ArgumentList $PosterArgs -WorkingDirectory $env:TEMP -Wait -PassThru -NoNewWindow -RedirectStandardOutput $FfmpegOut -RedirectStandardError $FfmpegErr
        if ($PosterProcess.ExitCode -ne 0 -or !(Test-Path -LiteralPath $PosterTarget)) {
            Write-Warning 'Video poster extraction failed; the hero will use its CSS background fallback before the first video frame.'
            $LandingContent = $LandingContent.Replace(' poster="/videos/onehealthnet-hero-poster.jpg"','')
        }
        Remove-Item $FfmpegOut,$FfmpegErr -Force -ErrorAction SilentlyContinue
    } else {
        Write-Warning 'FFmpeg not found. Installing the supplied 2560x1440 landscape MP4 without re-encoding (approximately 23 MB).'
        Copy-Item -LiteralPath $TempSource -Destination $VideoTarget -Force
        $LandingContent = $LandingContent.Replace(' poster="/videos/onehealthnet-hero-poster.jpg"','')
    }

    # Install the V3 editorial landing page. All existing API calls, authentication-aware routes,
    # disease data loading and safety copy remain in the component.
    if (!$LandingOld.Contains($LandingMarker)) {
        [System.IO.File]::WriteAllText($LandingFile,$LandingContent,$Utf8)
    }

    # Upgrade old navigation only if the V2 accessible/auth-aware navigation is not already installed.
    if (!$NavOld.Contains($NavMarker)) {
        [System.IO.File]::WriteAllText($NavFile,$NavContent,$Utf8)
    }

    # New global design system styles every existing route without changing its business logic.
    [System.IO.File]::WriteAllText($UiCssFile,$UiCssContent,$Utf8)

    $RefinementImport = 'import "./assets/styles/onehealthnet-product-ui-v4.css";'
    $MainJsNew = $MainJsOld
    if (!$MainJsNew.Contains($RefinementImport)) {
        $MainJsNew = $MainJsNew.Replace('import "./assets/styles/main.css";','import "./assets/styles/main.css";' + "`r`n" + $RefinementImport)
        if ($MainJsNew -eq $MainJsOld) { throw 'Could not insert the V4 stylesheet import into main.js.' }
    }
    [System.IO.File]::WriteAllText($MainJs,$MainJsNew,$Utf8)

    # Update fonts. The CSS has system fallbacks if Google Fonts is unavailable.
    $fontPattern = '<link\s+href="https://fonts\.googleapis\.com/css2\?family=[^"]+"\s+rel="stylesheet"\s*/?>'
    if ([regex]::IsMatch($IndexOld,$fontPattern)) {
        $IndexNew = [regex]::Replace($IndexOld,$fontPattern,$FontLink,1)
    } else {
        $IndexNew = $IndexOld.Replace('</head>',"    $FontLink`r`n  </head>")
    }
    [System.IO.File]::WriteAllText($IndexFile,$IndexNew,$Utf8)

    # Preserve source/license provenance. The package owner should retain the license proof supplied with the asset.
    $Credit = @"
OneHealthNet local hero background
Source archive: $([System.IO.Path]::GetFileName($AuroraZipPath))
Asset: Aurora-Borealis-Background-[Landscape].mp4
Installed file: public/videos/onehealthnet-hero.mp4
Purpose: muted, looping landing-page hero background only.
Note: retain the original download and confirm its license/redistribution terms before public deployment.
"@
    [System.IO.File]::WriteAllText((Join-Path $VideoDirectory 'VIDEO-SOURCE-NOTE.txt'),$Credit,$Utf8)

    # Compile source files and verify key assets before leaving the patch in place.
    $LandingCheck = [System.IO.File]::ReadAllText($LandingFile)
    $NavCheck = [System.IO.File]::ReadAllText($NavFile)
    $MainJsCheck = [System.IO.File]::ReadAllText($MainJs)
    $CssCheck = [System.IO.File]::ReadAllText($UiCssFile)
    $IndexCheck = [System.IO.File]::ReadAllText($IndexFile)
    if (!$LandingCheck.Contains('ONEHEALTHNET LANDING HERO V3') -or !$LandingCheck.Contains('/videos/onehealthnet-hero.mp4') -or $LandingCheck.Contains('HeroVisual')) { throw 'Landing page verification failed.' }
    if (!$NavCheck.Contains('auth.logout') -or !$NavCheck.Contains('ohn-mobile-navigation')) { throw 'Navigation verification failed.' }
    if (!$MainJsCheck.Contains($RefinementImport) -or !$CssCheck.Contains($CssMarker)) { throw 'Global design stylesheet import verification failed.' }
    if (!$IndexCheck.Contains('family=DM+Sans') -or !$IndexCheck.Contains('family=Manrope')) { throw 'Typography font link verification failed.' }
    if (!(Test-Path -LiteralPath $VideoTarget)) { throw 'Aurora video installation verification failed.' }

    Set-Location $Frontend
    Write-Host "`nRunning frontend production build..." -ForegroundColor Cyan
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend production build failed.' }

    Write-Host "`nONEHEALTHNET UI/UX V4: PASS" -ForegroundColor Green
    Write-Host 'AURORA VIDEO: INSTALLED' -ForegroundColor Green
    Write-Host 'LANDING HERO: EDITORIAL V3 / PREVIEW REMOVED' -ForegroundColor Green
    Write-Host 'NAVIGATION: AUTH-AWARE / RESPONSIVE' -ForegroundColor Green
    Write-Host 'GLOBAL DESIGN SYSTEM: ALL EXISTING ROUTES' -ForegroundColor Green
    Write-Host 'TYPOGRAPHY: MANROPE + DM SANS' -ForegroundColor Green
    Write-Host 'PRODUCTION BUILD: PASS' -ForegroundColor Green
    Write-Host "`nBackups created with suffix .uiux_v4_$Stamp.bak" -ForegroundColor Cyan
    foreach ($file in $Backups.Keys) { Write-Host "  $($Backups[$file])" }
    if ($VideoBackup) { Write-Host "  $VideoBackup" }
    if ($PosterBackup) { Write-Host "  $PosterBackup" }
}
catch {
    Write-Warning 'Patch/build failed. Restoring backed-up source files.'
    foreach ($file in $Backups.Keys) {
        if (Test-Path -LiteralPath $Backups[$file]) { Copy-Item -LiteralPath $Backups[$file] -Destination $file -Force }
    }
    if ($VideoBackup -and (Test-Path -LiteralPath $VideoBackup)) { Copy-Item -LiteralPath $VideoBackup -Destination $VideoTarget -Force }
    elseif (Test-Path -LiteralPath $VideoTarget) { Remove-Item -LiteralPath $VideoTarget -Force }
    if ($PosterBackup -and (Test-Path -LiteralPath $PosterBackup)) { Copy-Item -LiteralPath $PosterBackup -Destination $PosterTarget -Force }
    elseif (Test-Path -LiteralPath $PosterTarget) { Remove-Item -LiteralPath $PosterTarget -Force }
    if (Test-Path -LiteralPath $UiCssFile) { Remove-Item -LiteralPath $UiCssFile -Force }
    throw
}
finally {
    if (Test-Path -LiteralPath $TempSource) { Remove-Item -LiteralPath $TempSource -Force -ErrorAction SilentlyContinue }
}
