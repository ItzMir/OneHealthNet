$ErrorActionPreference = "Stop"

$Frontend = "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
$LandingFile = Join-Path $Frontend "src\views\LandingPage.vue"
$NavFile = Join-Path $Frontend "src\components\NavBar.vue"
$MainCss = Join-Path $Frontend "src\assets\styles\main.css"
$AppFile = Join-Path $Frontend "src\App.vue"
$RouterFile = Join-Path $Frontend "src\router\index.js"
$Marker = "ONEHEALTHNET LANDING V2"
$NavMarker = "ONEHEALTHNET NAVIGATION V2"
$FoundationMarker = "/* ONEHEALTHNET UX FOUNDATION V1 */"

foreach ($file in @($LandingFile,$NavFile,$MainCss,$AppFile,$RouterFile)) {
    if (!(Test-Path -LiteralPath $file)) { throw "Required file not found: $file" }
}

$landingOld = [System.IO.File]::ReadAllText($LandingFile)
$navOld = [System.IO.File]::ReadAllText($NavFile)
$cssOld = [System.IO.File]::ReadAllText($MainCss)
$appOld = [System.IO.File]::ReadAllText($AppFile)
$routerText = [System.IO.File]::ReadAllText($RouterFile)

if ($landingOld.Contains($Marker) -or $navOld.Contains($NavMarker)) {
    throw "Landing/navigation V2 already appears to be installed. No files were changed."
}
foreach ($route in @('/assessment','/progress','/recommendations','/how-it-works','/register','/login','/profile','/settings')) {
    if (!$routerText.Contains($route)) { throw "Expected route is missing from router: $route. No files were changed." }
}
if (!$landingOld.Contains('fetchDiseases')) { throw "Landing page no longer matches the expected source. No files were changed." }
if (!$navOld.Contains('useAuthStore') -or !$navOld.Contains('auth.logout')) { throw "Navigation auth implementation does not match expected source. No files were changed." }

$Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$FilesToBackup = @($LandingFile,$NavFile,$MainCss,$AppFile)
$Backups = @{}
foreach ($file in $FilesToBackup) {
    $backup = "$file.landingnav_$Stamp.bak"
    Copy-Item -LiteralPath $file -Destination $backup
    $Backups[$file] = $backup
}
Write-Host "Backups created with suffix .landingnav_$Stamp.bak" -ForegroundColor DarkGray

$Utf8 = New-Object System.Text.UTF8Encoding($false)

$LandingContent = @'
<!-- ONEHEALTHNET LANDING V2 -->
<template>
  <div class="landing-page">
    <section class="hero-section">
      <div class="hero-ambient hero-ambient--one" aria-hidden="true"></div>
      <div class="hero-ambient hero-ambient--two" aria-hidden="true"></div>
      <div class="container hero-grid">
        <div class="hero-copy">
          <div class="eyebrow hero-eyebrow"><span class="eyebrow-pulse"></span> BANGLADESH-FIRST · PATIENT-CENTRED HEALTH</div>
          <h1>Your health information deserves <span class="gradient-text-animated">a clearer story.</span></h1>
          <p class="hero-description">
            Bring your health details together, understand research-stage screening estimates, and prepare for a more informed conversation with a healthcare professional.
          </p>

          <div class="hero-actions">
            <router-link :to="primaryPath" class="btn btn-primary hero-primary">
              {{ primaryLabel }} <ArrowRight :size="18" :stroke-width="2" />
            </router-link>
            <router-link to="/how-it-works" class="btn btn-ghost hero-secondary">
              Explore how it works <ArrowUpRight :size="17" />
            </router-link>
          </div>

          <div class="hero-assurances" aria-label="Platform principles">
            <span><ShieldCheck :size="16" /> Your saved health context</span>
            <span><Activity :size="16" /> Screening, not diagnosis</span>
            <span><FileText :size="16" /> Consultation preparation</span>
          </div>
        </div>

        <div class="hero-visual-wrap" aria-label="Illustrative preview of the OneHealthNet experience">
          <div class="visual-orbit visual-orbit--outer" aria-hidden="true"></div>
          <div class="visual-orbit visual-orbit--inner" aria-hidden="true"></div>
          <div class="visual-glow" aria-hidden="true"></div>

          <div class="preview-card glass-panel">
            <div class="preview-topbar">
              <div class="preview-brand"><span class="preview-mark"><span></span></span><span>OneHealthNet</span></div>
              <span class="preview-label">PRODUCT PREVIEW</span>
            </div>

            <div class="preview-heading">
              <div>
                <span class="mini-eyebrow">YOUR PERSONAL HEALTH SPACE</span>
                <h2>A clearer view, in one place.</h2>
              </div>
              <span class="preview-sparkle"><Sparkles :size="19" /></span>
            </div>

            <div class="preview-overview">
              <div class="preview-overview-main">
                <span class="preview-kicker">SCREENING SCOPE</span>
                <div class="preview-number-row"><strong>07</strong><span>chronic health areas</span></div>
                <div class="preview-segments" aria-hidden="true">
                  <i v-for="n in 7" :key="n" :class="`segment segment-${n}`"></i>
                </div>
                <span class="preview-footnote">Research-stage estimates · Not diagnoses</span>
              </div>
              <div class="preview-side-note">
                <div class="preview-side-icon"><ClipboardList :size="18" /></div>
                <strong>Health context</strong>
                <span>Recorded details and model signals</span>
              </div>
            </div>

            <div class="preview-flow">
              <div class="preview-flow-head"><span>YOUR JOURNEY</span><span>CONNECTED WORKSPACE</span></div>
              <div class="preview-flow-steps">
                <div class="preview-flow-step"><span class="flow-icon flow-icon--teal"><Activity :size="16" /></span><span><b>Screen</b><small>Capture health details</small></span></div>
                <div class="flow-connector" aria-hidden="true"></div>
                <div class="preview-flow-step"><span class="flow-icon flow-icon--blue"><FileText :size="16" /></span><span><b>Understand</b><small>Review estimates</small></span></div>
                <div class="flow-connector" aria-hidden="true"></div>
                <div class="preview-flow-step"><span class="flow-icon flow-icon--violet"><CalendarCheck2 :size="16" /></span><span><b>Prepare</b><small>Organise a visit</small></span></div>
              </div>
            </div>

            <div class="preview-disclaimer"><ShieldCheck :size="15" /> Educational support designed to complement professional care.</div>
          </div>

          <div class="float-card float-card--top"><span class="float-icon float-icon--teal"><HeartPulse :size="17" /></span><span><b>Health, in context</b><small>Not just a number</small></span></div>
          <div class="float-card float-card--bottom"><span class="float-icon float-icon--violet"><MessagesSquare :size="17" /></span><span><b>Prepare with clarity</b><small>Questions · records · context</small></span></div>
        </div>
      </div>

      <div class="container hero-bottom">
        <div class="hero-bottom-line"></div>
        <span>BUILT AROUND THE PERSON, NOT JUST THE PREDICTION</span>
        <div class="hero-bottom-line"></div>
      </div>
    </section>

    <section class="principles-strip" aria-label="OneHealthNet principles">
      <div class="container principles-grid">
        <div class="principle-item"><span class="principle-icon"><LockKeyhole :size="18" /></span><span><b>Personal context</b><small>Bring your saved information together</small></span></div>
        <div class="principle-item"><span class="principle-icon"><Activity :size="18" /></span><span><b>Understand the estimates</b><small>See screening signals in context</small></span></div>
        <div class="principle-item"><span class="principle-icon"><Stethoscope :size="18" /></span><span><b>Prepare for a conversation</b><small>Organise what to discuss with a professional</small></span></div>
      </div>
    </section>

    <section class="section journey-section">
      <div class="container">
        <div class="section-heading section-heading--center">
          <span class="eyebrow">A MORE CONNECTED HEALTH JOURNEY</span>
          <h2>From scattered details to <span class="gradient-text">a more useful visit.</span></h2>
          <p>OneHealthNet brings three practical parts of the screening journey into one experience.</p>
        </div>

        <div class="journey-grid">
          <article v-for="step in journeySteps" :key="step.number" class="journey-card glass-panel glass-panel--hover">
            <div class="journey-card-top"><span class="journey-icon" :class="step.tone"><component :is="step.icon" :size="21" :stroke-width="1.8" /></span><span class="journey-number">{{ step.number }}</span></div>
            <h3>{{ step.title }}</h3>
            <p>{{ step.description }}</p>
            <router-link :to="step.to" class="journey-link">{{ step.link }} <ArrowUpRight :size="15" /></router-link>
          </article>
        </div>
      </div>
    </section>

    <section class="section workspace-section">
      <div class="container workspace-grid">
        <div class="workspace-copy">
          <span class="eyebrow">MORE THAN A SCREENING RESULT</span>
          <h2>A health workspace that keeps the <span class="gradient-text">bigger picture</span> in view.</h2>
          <p>Health information can be difficult to piece together. OneHealthNet is being developed to help people review the information they have, understand the limits of model estimates, and prepare for the next conversation.</p>
          <router-link :to="primaryPath" class="text-link">{{ auth.isAuthenticated ? 'Continue to your assessment' : 'Start with OneHealthNet' }} <ArrowRight :size="16" /></router-link>
        </div>

        <div class="workspace-features">
          <article class="workspace-feature workspace-feature--wide">
            <span class="feature-icon feature-icon--teal"><ClipboardList :size="20" /></span>
            <div><h3>Screening with context</h3><p>Review seven research-stage screening estimates alongside the information entered in your assessment.</p></div>
            <span class="feature-index">01</span>
          </article>
          <article class="workspace-feature">
            <span class="feature-icon feature-icon--blue"><ChartColumnIncreasing :size="20" /></span>
            <div><h3>Understand model signals</h3><p>See which recorded inputs influenced an estimate, without treating attribution as causation.</p></div>
            <span class="feature-index">02</span>
          </article>
          <article class="workspace-feature">
            <span class="feature-icon feature-icon--violet"><FileText :size="20" /></span>
            <div><h3>Prepare for appointments</h3><p>Organise measurements, useful questions and educational preparation notes for a healthcare visit.</p></div>
            <span class="feature-index">03</span>
          </article>
        </div>
      </div>
    </section>

    <section id="screening-areas" class="section screening-section">
      <div class="container">
        <div class="section-heading section-heading--split">
          <div><span class="eyebrow">CURRENT MODEL SCOPE</span><h2>Seven areas. <span class="gradient-text">One broader view.</span></h2></div>
          <p>The current research model explores these chronic-health areas. Individual outputs are estimates from the model, not confirmed conditions or clinical diagnoses.</p>
        </div>

        <div v-if="loadingDiseases" class="screening-loading glass-panel" role="status"><span class="loading-pulse"></span> Loading screening areas…</div>
        <div v-else-if="diseases.length" class="screening-grid">
          <article v-for="(disease, index) in diseases" :key="disease.id" class="screening-card glass-panel glass-panel--hover">
            <div class="screening-card-top"><span class="screening-icon" :class="`screening-tone-${index % 4}`"><component :is="screeningIcons[index % screeningIcons.length]" :size="19" :stroke-width="1.8" /></span><span class="screening-count">0{{ index + 1 }}</span></div>
            <h3>{{ disease.name }}</h3>
            <p>{{ disease.short_description }}</p>
          </article>
        </div>
        <div v-else class="screening-loading glass-panel">Screening descriptions are temporarily unavailable. You can still explore how OneHealthNet works.</div>
      </div>
    </section>

    <section class="section clarity-section">
      <div class="container">
        <div class="clarity-card glass-panel">
          <div class="clarity-icon"><ShieldCheck :size="24" /></div>
          <div class="clarity-copy"><span class="eyebrow">IMPORTANT TO UNDERSTAND</span><h2>Support for better conversations. <span class="gradient-text">Not a replacement for care.</span></h2><p>OneHealthNet is a university development project. Screening estimates and AI-generated preparation content are educational outputs, not diagnoses or treatment instructions. A qualified healthcare professional should interpret health information and make clinical decisions.</p></div>
          <router-link to="/how-it-works" class="clarity-link">How it works <ArrowUpRight :size="16" /></router-link>
        </div>
      </div>
    </section>

    <section class="section final-cta-section">
      <div class="container">
        <div class="final-cta-card">
          <div class="cta-orb cta-orb--one" aria-hidden="true"></div><div class="cta-orb cta-orb--two" aria-hidden="true"></div>
          <div class="final-cta-content"><span class="eyebrow"><Sparkles :size="14" /> YOUR NEXT STEP STARTS HERE</span><h2>Make more sense of the health information you already have.</h2><p>Start with a structured assessment and build a clearer foundation for your next healthcare conversation.</p><div class="final-cta-actions"><router-link :to="primaryPath" class="btn btn-primary">{{ primaryLabel }} <ArrowRight :size="18" /></router-link><router-link to="/how-it-works" class="btn btn-ghost">See how it works</router-link></div></div>
          <div class="cta-decoration" aria-hidden="true"><div class="cta-ring cta-ring--one"></div><div class="cta-ring cta-ring--two"></div><div class="cta-ring cta-ring--three"></div><span class="cta-center"><HeartPulse :size="38" /></span></div>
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
  ChartColumnIncreasing,
  CalendarCheck2,
  ClipboardList,
  Droplet,
  FileText,
  FlaskConical,
  Gauge,
  Heart,
  HeartPulse,
  LockKeyhole,
  MessagesSquare,
  ShieldCheck,
  Sparkles,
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
  { number: "01", title: "Capture your health context", description: "Enter relevant health details in a structured assessment and save them as part of your personal screening history.", link: "Start an assessment", to: "/assessment", icon: ClipboardList, tone: "tone-teal" },
  { number: "02", title: "Review the screening picture", description: "Explore your seven model estimates and the recorded input signals that contributed to each result.", link: "How it works", to: "/how-it-works", icon: Activity, tone: "tone-blue" },
  { number: "03", title: "Prepare for a conversation", description: "Bring together your recorded measurements, preparation notes and questions for a healthcare professional.", link: "See the workflow", to: "/how-it-works", icon: CalendarCheck2, tone: "tone-violet" },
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
.landing-page { position:relative; overflow:clip; }
.hero-section { position:relative; isolation:isolate; padding:clamp(42px,6vw,82px) 0 28px; }
.hero-ambient { position:absolute; z-index:-1; pointer-events:none; border-radius:50%; filter:blur(2px); }
.hero-ambient--one { width:min(68vw,900px); height:620px; top:-220px; right:-13%; background:radial-gradient(ellipse,rgba(67,220,195,.12),rgba(66,163,220,.055) 42%,transparent 71%); animation:ambient-drift 18s ease-in-out infinite alternate; }
.hero-ambient--two { width:min(42vw,560px); height:470px; left:-16%; top:120px; background:radial-gradient(ellipse,rgba(139,121,230,.10),transparent 70%); animation:ambient-drift 23s ease-in-out infinite alternate-reverse; }
.hero-grid { display:grid; grid-template-columns:minmax(0,1.02fr) minmax(390px,.98fr); align-items:center; gap:clamp(34px,5vw,78px); }
.hero-copy { max-width:690px; padding-block:18px; }
.hero-eyebrow { display:inline-flex; align-items:center; gap:10px; color:#a8c9d1; }
.eyebrow-pulse { width:8px; height:8px; flex:0 0 8px; border-radius:50%; background:#64e5ce; box-shadow:0 0 0 5px rgba(100,229,206,.10),0 0 18px rgba(100,229,206,.55); animation:eyebrow-pulse 2.8s ease-in-out infinite; }
.hero-copy h1 { max-width:760px; margin:25px 0 21px; font-size:clamp(3rem,5.4vw,5.45rem); font-weight:750; line-height:1.015; letter-spacing:-.065em; }
.hero-description { max-width:610px; color:#b4c4d3; font-size:clamp(1rem,1.15vw,1.13rem); line-height:1.82; }
.hero-actions { display:flex; align-items:center; gap:13px; flex-wrap:wrap; margin-top:31px; }
.hero-primary,.hero-secondary { min-height:52px; padding-inline:22px; }
.hero-primary { gap:12px; }
.hero-secondary { gap:10px; }
.hero-assurances { display:flex; flex-wrap:wrap; gap:12px 22px; margin-top:30px; }
.hero-assurances span { display:inline-flex; align-items:center; gap:7px; color:#8499ac; font-size:.76rem; }
.hero-assurances svg { color:#70dcca; }
.hero-visual-wrap { position:relative; min-height:550px; display:grid; place-items:center; isolation:isolate; }
.visual-glow { position:absolute; inset:12% 3%; z-index:-1; background:radial-gradient(ellipse,rgba(73,217,195,.16),rgba(99,189,242,.075) 48%,transparent 72%); filter:blur(24px); }
.visual-orbit { position:absolute; z-index:-1; left:50%; top:50%; border:1px solid rgba(106,208,208,.12); border-radius:50%; transform:translate(-50%,-50%); }
.visual-orbit--outer { width:530px; height:530px; animation:orbit-turn 46s linear infinite; }
.visual-orbit--outer::before,.visual-orbit--outer::after { content:""; position:absolute; width:8px; height:8px; border-radius:50%; background:#6ce5d0; box-shadow:0 0 20px rgba(108,229,208,.75); }
.visual-orbit--outer::before { top:13%; left:22%; }.visual-orbit--outer::after { right:12%; bottom:25%; background:#a895f2; }
.visual-orbit--inner { width:420px; height:420px; border-style:dashed; border-color:rgba(102,176,226,.12); animation:orbit-turn 64s linear infinite reverse; }
.preview-card { position:relative; z-index:2; width:min(100%,490px); padding:23px; border-radius:25px; background:linear-gradient(148deg,rgba(19,39,56,.96),rgba(9,22,35,.96)); border-color:rgba(130,205,205,.22); box-shadow:0 32px 100px -48px rgba(0,0,0,.95),0 1px 0 rgba(255,255,255,.075) inset,0 0 80px rgba(67,203,190,.075); animation:preview-float 7s ease-in-out infinite; }
.preview-topbar,.preview-brand,.preview-heading,.preview-number-row,.preview-flow-head,.preview-flow-step,.preview-disclaimer { display:flex; align-items:center; }
.preview-topbar { justify-content:space-between; padding-bottom:17px; border-bottom:1px solid rgba(155,190,211,.12); }
.preview-brand { gap:8px; color:#dceaf1; font-size:.81rem; font-weight:700; }
.preview-mark { width:21px; height:21px; display:grid; place-items:center; border-radius:7px; background:linear-gradient(145deg,#5be2cb,#5dbce8 58%,#a18de8); box-shadow:0 0 16px rgba(73,217,195,.25); }
.preview-mark span { width:10px; height:3px; position:relative; background:#08202a; border-radius:2px; }
.preview-mark span::after { content:""; position:absolute; width:3px; height:10px; top:50%; left:50%; background:#08202a; border-radius:2px; transform:translate(-50%,-50%); }
.preview-label,.mini-eyebrow,.preview-kicker,.preview-flow-head { font-size:.59rem; font-weight:700; letter-spacing:.13em; color:#8ba6b6; }
.preview-label { padding:5px 8px; border:1px solid rgba(118,213,198,.19); border-radius:999px; color:#84dfcf; background:rgba(73,217,195,.055); }
.preview-heading { justify-content:space-between; gap:14px; padding:23px 0 18px; }
.preview-heading h2 { max-width:290px; margin-top:7px; color:#f0f7fa; font-size:1.43rem; letter-spacing:-.04em; line-height:1.2; }
.preview-sparkle { width:39px; height:39px; display:grid; place-items:center; border:1px solid rgba(168,149,245,.22); border-radius:13px; color:#c6b9ff; background:rgba(168,149,245,.09); }
.preview-overview { display:grid; grid-template-columns:1.1fr .9fr; gap:11px; }
.preview-overview-main,.preview-side-note { min-width:0; padding:15px; border:1px solid rgba(147,184,203,.13); border-radius:16px; background:rgba(255,255,255,.027); }
.preview-number-row { gap:10px; margin:5px 0 10px; }
.preview-number-row strong { color:#f2fafb; font-family:var(--font-display); font-size:2.35rem; line-height:1; letter-spacing:-.06em; }
.preview-number-row span { max-width:82px; color:#9eb2c1; font-size:.69rem; line-height:1.35; }
.preview-segments { display:flex; gap:4px; }
.preview-segments i { display:block; height:5px; flex:1; border-radius:99px; background:linear-gradient(90deg,#4bd9c0,#57bce9); opacity:.86; }
.preview-segments .segment-3,.preview-segments .segment-6 { background:linear-gradient(90deg,#62b8e7,#9d8fe7); }
.preview-footnote { display:block; margin-top:9px; color:#71899a; font-size:.61rem; }
.preview-side-note { display:flex; flex-direction:column; align-items:flex-start; justify-content:center; gap:8px; }
.preview-side-icon { display:grid; place-items:center; width:34px; height:34px; border-radius:11px; background:rgba(93,185,231,.10); color:#82d1f1; }
.preview-side-note strong { color:#e3eff5; font-size:.8rem; }
.preview-side-note span { color:#849bad; font-size:.68rem; line-height:1.45; }
.preview-flow { margin-top:12px; padding:15px; border:1px solid rgba(147,184,203,.13); border-radius:16px; background:rgba(255,255,255,.022); }
.preview-flow-head { justify-content:space-between; gap:8px; }
.preview-flow-head span:last-child { color:#698294; font-size:.53rem; }
.preview-flow-steps { display:flex; align-items:center; justify-content:space-between; gap:7px; margin-top:15px; }
.preview-flow-step { min-width:0; gap:8px; }
.preview-flow-step > span:last-child { display:flex; flex-direction:column; gap:2px; }
.preview-flow-step b { color:#dceaf1; font-size:.69rem; }
.preview-flow-step small { color:#8199a9; font-size:.58rem; white-space:nowrap; }
.flow-icon,.float-icon { flex:0 0 auto; display:grid; place-items:center; border-radius:11px; }
.flow-icon { width:31px; height:31px; }
.flow-icon--teal,.float-icon--teal { color:#6ce2cc; background:rgba(73,217,195,.12); }
.flow-icon--blue { color:#79c9ee; background:rgba(99,189,242,.12); }
.flow-icon--violet,.float-icon--violet { color:#b6a5fa; background:rgba(169,149,245,.12); }
.flow-connector { height:1px; flex:1; min-width:9px; max-width:26px; background:linear-gradient(90deg,rgba(73,217,195,.5),rgba(99,189,242,.4),rgba(169,149,245,.4)); }
.preview-disclaimer { gap:7px; margin-top:15px; color:#7f9b9f; font-size:.65rem; }
.preview-disclaimer svg { flex:0 0 auto; color:#6dd8c5; }
.float-card { position:absolute; z-index:3; display:flex; align-items:center; gap:10px; padding:11px 14px; border:1px solid rgba(150,197,206,.18); border-radius:15px; background:rgba(9,23,36,.91); box-shadow:0 16px 40px -24px rgba(0,0,0,.9),0 1px 0 rgba(255,255,255,.05) inset; backdrop-filter:blur(18px); animation:float-card 6s ease-in-out infinite; }
.float-card--top { top:13%; right:-3%; }.float-card--bottom { bottom:13%; left:-6%; animation-delay:-2.4s; }
.float-icon { width:34px; height:34px; }
.float-card > span:last-child { display:flex; flex-direction:column; gap:2px; }
.float-card b { color:#e7f2f7; font-size:.72rem; }.float-card small { color:#8199a9; font-size:.62rem; }
.hero-bottom { display:flex; align-items:center; gap:20px; margin-top:22px; }
.hero-bottom span { flex:0 0 auto; color:#72899a; font-size:.61rem; font-weight:700; letter-spacing:.15em; text-align:center; }
.hero-bottom-line { height:1px; flex:1; background:linear-gradient(90deg,transparent,rgba(133,185,193,.23),transparent); }
.principles-strip { position:relative; border-top:1px solid rgba(143,184,201,.10); border-bottom:1px solid rgba(143,184,201,.10); background:rgba(12,27,41,.42); }
.principles-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:20px; padding-block:22px; }
.principle-item { display:flex; align-items:center; justify-content:center; gap:12px; min-width:0; }
.principle-icon { width:39px; height:39px; flex:0 0 39px; display:grid; place-items:center; border:1px solid rgba(102,211,199,.17); border-radius:13px; color:#72d9c9; background:rgba(73,217,195,.07); }
.principle-item > span:last-child { display:flex; flex-direction:column; gap:2px; }
.principle-item b { color:#dce8ef; font-size:.78rem; font-weight:650; }.principle-item small { color:#8297a8; font-size:.66rem; line-height:1.4; }
.section-heading { max-width:760px; margin:0 auto 34px; }.section-heading--center { text-align:center; }.section-heading h2,.workspace-copy h2 { margin:12px 0 13px; color:#eef5fa; font-size:clamp(2rem,3.3vw,3.1rem); line-height:1.1; letter-spacing:-.05em; }.section-heading p { max-width:630px; margin-inline:auto; color:#98acbc; font-size:.95rem; line-height:1.75; }
.journey-section { padding-top:clamp(66px,7vw,100px); }
.journey-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:17px; }
.journey-card { position:relative; display:flex; flex-direction:column; min-height:250px; padding:25px; border-radius:21px; background:linear-gradient(150deg,rgba(19,37,54,.83),rgba(11,24,38,.82)); }
.journey-card-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:20px; }
.journey-icon,.feature-icon { display:grid; place-items:center; width:44px; height:44px; border-radius:15px; }
.tone-teal,.feature-icon--teal { color:#6fe0cb; background:rgba(73,217,195,.10); border:1px solid rgba(73,217,195,.17); }.tone-blue,.feature-icon--blue { color:#78c9ef; background:rgba(99,189,242,.10); border:1px solid rgba(99,189,242,.17); }.tone-violet,.feature-icon--violet { color:#b7a6fb; background:rgba(169,149,245,.10); border:1px solid rgba(169,149,245,.17); }
.journey-number,.feature-index { color:#6e8799; font-family:var(--font-mono); font-size:.71rem; }
.journey-card h3 { color:#eaf3f7; font-size:1.08rem; margin-bottom:9px; }.journey-card p { color:#91a5b5; font-size:.84rem; line-height:1.7; }.journey-link { display:inline-flex; align-items:center; gap:7px; margin-top:auto; padding-top:20px; color:#75dfd0; font-size:.78rem; font-weight:650; }.journey-link svg { transition:transform .2s ease; }.journey-link:hover svg { transform:translate(2px,-2px); }
.workspace-section { padding-top:clamp(65px,7vw,95px); }.workspace-grid { display:grid; grid-template-columns:minmax(0,.85fr) minmax(0,1.15fr); align-items:center; gap:clamp(35px,6vw,82px); }.workspace-copy h2 { max-width:520px; }.workspace-copy > p { max-width:520px; color:#9bafbf; line-height:1.8; font-size:.93rem; }.text-link { display:inline-flex; align-items:center; gap:9px; margin-top:24px; color:#72dfd0; font-size:.84rem; font-weight:650; }.text-link svg { transition:transform .2s ease; }.text-link:hover svg { transform:translateX(4px); }
.workspace-features { display:flex; flex-direction:column; gap:11px; }.workspace-feature { position:relative; display:flex; align-items:flex-start; gap:16px; padding:19px 48px 19px 19px; border:1px solid rgba(147,184,203,.13); border-radius:18px; background:linear-gradient(145deg,rgba(19,37,54,.75),rgba(11,23,37,.72)); transition:transform .22s ease,border-color .22s ease,background .22s ease; }.workspace-feature:hover { transform:translateX(4px); border-color:rgba(112,218,204,.30); background:rgba(19,41,54,.88); }.workspace-feature > div { min-width:0; }.workspace-feature h3 { color:#e7f1f6; font-size:.91rem; margin:2px 0 5px; }.workspace-feature p { color:#91a7b7; font-size:.77rem; line-height:1.65; }.workspace-feature .feature-index { position:absolute; top:18px; right:18px; }
.screening-section { padding-top:clamp(65px,7vw,95px); }.section-heading--split { display:flex; align-items:flex-end; justify-content:space-between; gap:35px; max-width:none; }.section-heading--split > div { flex:1; }.section-heading--split h2 { max-width:560px; }.section-heading--split > p { max-width:455px; margin:0 0 5px; font-size:.86rem; }.screening-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:13px; }.screening-card { min-width:0; min-height:180px; padding:19px; border-radius:18px; background:linear-gradient(150deg,rgba(19,37,54,.78),rgba(10,23,37,.78)); }.screening-card-top { display:flex; align-items:center; justify-content:space-between; margin-bottom:18px; }.screening-icon { width:39px; height:39px; display:grid; place-items:center; border:1px solid rgba(112,218,204,.16); border-radius:13px; color:#75dfd0; background:rgba(73,217,195,.08); }.screening-tone-1 { color:#83cbed; border-color:rgba(99,189,242,.17); background:rgba(99,189,242,.08); }.screening-tone-2 { color:#b5a6f5; border-color:rgba(169,149,245,.17); background:rgba(169,149,245,.08); }.screening-tone-3 { color:#e3bd78; border-color:rgba(227,189,120,.16); background:rgba(227,189,120,.07); }.screening-count { color:#6e8799; font-family:var(--font-mono); font-size:.68rem; }.screening-card h3 { margin-bottom:7px; color:#e8f1f6; font-size:.91rem; }.screening-card p { color:#8fa5b5; font-size:.74rem; line-height:1.62; }
.screening-loading { display:flex; align-items:center; gap:10px; min-height:88px; padding:20px; color:#8ea6b5; font-size:.84rem; }.loading-pulse { width:8px; height:8px; border-radius:50%; background:#67ddc9; box-shadow:0 0 0 5px rgba(103,221,201,.10); animation:eyebrow-pulse 1.5s ease-in-out infinite; }
.clarity-section { padding-top:26px; }.clarity-card { display:grid; grid-template-columns:52px minmax(0,1fr) auto; align-items:center; gap:20px; padding:clamp(22px,3.4vw,36px); border-color:rgba(111,208,195,.18); background:linear-gradient(120deg,rgba(16,43,51,.79),rgba(17,30,48,.84) 58%,rgba(24,24,47,.75)); }.clarity-icon { width:48px; height:48px; display:grid; place-items:center; border:1px solid rgba(102,220,199,.20); border-radius:15px; color:#73dfcd; background:rgba(73,217,195,.09); }.clarity-copy h2 { margin:7px 0 8px; color:#eaf3f7; font-size:1.25rem; letter-spacing:-.03em; }.clarity-copy p { max-width:800px; color:#9db2bf; font-size:.78rem; line-height:1.7; }.clarity-link { display:inline-flex; align-items:center; gap:7px; white-space:nowrap; color:#79dfd0; font-size:.78rem; font-weight:650; }
.final-cta-section { padding-top:clamp(50px,6vw,80px); padding-bottom:clamp(68px,8vw,110px); }.final-cta-card { position:relative; isolation:isolate; display:grid; grid-template-columns:minmax(0,1fr) 300px; align-items:center; gap:30px; min-height:300px; overflow:hidden; padding:clamp(28px,5vw,58px); border:1px solid rgba(119,207,202,.22); border-radius:28px; background:linear-gradient(112deg,rgba(17,49,57,.94),rgba(13,31,49,.96) 58%,rgba(29,28,54,.94)); box-shadow:0 24px 75px -48px rgba(46,201,185,.25),0 1px 0 rgba(255,255,255,.06) inset; }.final-cta-content { position:relative; z-index:2; max-width:700px; }.final-cta-content .eyebrow { display:inline-flex; align-items:center; gap:8px; color:#8fe6d7; }.final-cta-content h2 { max-width:650px; margin:14px 0 12px; color:#f0f7fa; font-size:clamp(2rem,3.6vw,3.15rem); line-height:1.08; letter-spacing:-.052em; }.final-cta-content p { max-width:560px; color:#a4b9c7; font-size:.9rem; line-height:1.7; }.final-cta-actions { display:flex; gap:12px; flex-wrap:wrap; margin-top:23px; }.final-cta-actions .btn { min-height:47px; }.cta-orb { position:absolute; z-index:-1; border-radius:50%; filter:blur(1px); }.cta-orb--one { width:430px; height:430px; top:-310px; left:25%; background:radial-gradient(circle,rgba(73,217,195,.16),transparent 68%); }.cta-orb--two { width:520px; height:520px; right:-260px; bottom:-360px; background:radial-gradient(circle,rgba(169,149,245,.18),transparent 68%); }.cta-decoration { position:relative; width:245px; height:245px; justify-self:center; display:grid; place-items:center; }.cta-ring { position:absolute; inset:0; border:1px solid rgba(118,215,205,.25); border-radius:50%; }.cta-ring--one { animation:orbit-turn 28s linear infinite; }.cta-ring--two { inset:24px; border-style:dashed; border-color:rgba(114,180,227,.27); animation:orbit-turn 38s linear infinite reverse; }.cta-ring--three { inset:49px; border-color:rgba(174,157,245,.27); }.cta-center { width:77px; height:77px; display:grid; place-items:center; border:1px solid rgba(134,228,213,.35); border-radius:25px; color:#81e8d6; background:linear-gradient(145deg,rgba(73,217,195,.20),rgba(99,189,242,.12),rgba(169,149,245,.18)); box-shadow:0 0 55px rgba(73,217,195,.14),0 1px 0 rgba(255,255,255,.09) inset; }
@keyframes ambient-drift { from { transform:translate3d(-2%,-1%,0) scale(1); } to { transform:translate3d(2%,2%,0) scale(1.08); } }
@keyframes orbit-turn { to { transform:translate(-50%,-50%) rotate(360deg); } }
@keyframes preview-float { 0%,100% { transform:translateY(0); } 50% { transform:translateY(-7px); } }
@keyframes float-card { 0%,100% { transform:translateY(0); } 50% { transform:translateY(-8px); } }
@keyframes eyebrow-pulse { 0%,100% { opacity:1; box-shadow:0 0 0 5px rgba(100,229,206,.10),0 0 18px rgba(100,229,206,.5); } 50% { opacity:.65; box-shadow:0 0 0 8px rgba(100,229,206,.035),0 0 9px rgba(100,229,206,.25); } }
@media (max-width:1180px) { .hero-grid { grid-template-columns:minmax(0,1fr) minmax(350px,.9fr); gap:25px; }.hero-copy h1 { font-size:clamp(2.9rem,5.4vw,4.65rem); }.hero-visual-wrap { min-height:510px; }.preview-card { padding:19px; }.float-card--top { right:-1%; }.float-card--bottom { left:-2%; }.screening-grid { grid-template-columns:repeat(3,minmax(0,1fr)); } }
@media (max-width:920px) { .hero-grid { grid-template-columns:1fr; gap:22px; }.hero-copy { max-width:760px; }.hero-copy h1 { max-width:740px; font-size:clamp(3.1rem,8vw,5.2rem); }.hero-visual-wrap { width:min(100%,650px); min-height:535px; margin:0 auto; }.principles-grid { gap:12px; }.principle-item { justify-content:flex-start; }.workspace-grid { grid-template-columns:1fr; gap:30px; }.workspace-copy { max-width:720px; }.screening-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }.final-cta-card { grid-template-columns:minmax(0,1fr) 210px; }.cta-decoration { width:190px; height:190px; } }
@media (max-width:680px) { .hero-section { padding-top:34px; }.hero-copy h1 { margin-top:20px; font-size:clamp(2.75rem,12vw,4rem); }.hero-description { font-size:.95rem; }.hero-assurances { gap:10px 15px; }.hero-assurances span { font-size:.69rem; }.hero-visual-wrap { min-height:470px; }.preview-card { padding:16px; }.preview-heading h2 { font-size:1.22rem; }.preview-overview { grid-template-columns:1fr .82fr; }.preview-flow { padding:12px; }.preview-flow-step { gap:5px; }.preview-flow-step b { font-size:.62rem; }.preview-flow-step small { font-size:.53rem; }.flow-icon { width:27px; height:27px; }.float-card { padding:9px 11px; }.float-card--top { top:3%; right:0; }.float-card--bottom { bottom:4%; left:0; }.visual-orbit--outer { width:430px; height:430px; }.visual-orbit--inner { width:345px; height:345px; }.hero-bottom { gap:10px; }.hero-bottom span { font-size:.49rem; letter-spacing:.09em; }.principles-grid { grid-template-columns:1fr; gap:15px; padding-block:19px; }.principle-item { justify-content:flex-start; }.journey-grid { grid-template-columns:1fr; }.journey-card { min-height:215px; }.section-heading--split { display:block; }.section-heading--split > p { margin-top:13px; }.screening-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }.screening-card { min-height:170px; padding:15px; }.screening-card h3 { font-size:.82rem; }.screening-card p { font-size:.69rem; }.clarity-card { grid-template-columns:44px minmax(0,1fr); gap:13px; }.clarity-icon { width:42px; height:42px; }.clarity-link { grid-column:2; }.final-cta-card { grid-template-columns:1fr; }.cta-decoration { position:absolute; width:140px; height:140px; right:-45px; top:-28px; opacity:.30; }.final-cta-content { max-width:100%; }.final-cta-content h2 { font-size:2rem; }.final-cta-content p { font-size:.83rem; } }
@media (max-width:390px) { .hero-visual-wrap { min-height:440px; }.preview-card { padding:13px; }.preview-label { font-size:.49rem; }.preview-flow-step small { white-space:normal; }.screening-grid { grid-template-columns:1fr; }.screening-card { min-height:0; }.hero-actions { align-items:stretch; flex-direction:column; }.hero-actions .btn { width:100%; }.hero-bottom span { font-size:.43rem; } }
@media (prefers-reduced-motion: reduce) { .hero-ambient,.eyebrow-pulse,.visual-orbit,.preview-card,.float-card,.cta-ring { animation:none !important; }.journey-card,.workspace-feature,.journey-link svg,.text-link svg { transition:none !important; } }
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
$AppCss = @'
.app-shell { min-height:100vh; display:flex; flex-direction:column; }
.app-shell main { position:relative; flex:1; width:100%; padding:112px 0 0; }
.app-shell main > * { position:relative; }
.demo-banner { position:fixed; top:0; left:0; right:0; z-index:90; padding:8px 16px; text-align:center; font-size:.76rem; line-height:1.45; color:#ffe7ad; background:rgba(99,65,12,.92); border-bottom:1px solid rgba(251,191,36,.32); backdrop-filter:blur(12px); }
@media(max-width:620px) { .app-shell main { padding-top:91px; } }
'@

try {
    if (!$cssOld.Contains($FoundationMarker)) {
        [System.IO.File]::AppendAllText($MainCss, "`r`n$GlobalCss`r`n", $Utf8)
        $appRegex = [regex]::new('(?s)<style scoped>.*?</style>')
        if ($appRegex.Matches($appOld).Count -ne 1) { throw "Cannot safely update App.vue shell styling." }
        $appNew = $appRegex.Replace($appOld, "<style scoped>`r`n$AppCss`r`n</style>", 1)
        [System.IO.File]::WriteAllText($AppFile, $appNew, $Utf8)
        Write-Host "UX FOUNDATION: installed (it was not present)." -ForegroundColor Green
    } else {
        Write-Host "UX FOUNDATION: already present; retained." -ForegroundColor Green
    }

    [System.IO.File]::WriteAllText($LandingFile, $LandingContent, $Utf8)
    [System.IO.File]::WriteAllText($NavFile, $NavContent, $Utf8)

    $landingCheck = [System.IO.File]::ReadAllText($LandingFile)
    $navCheck = [System.IO.File]::ReadAllText($NavFile)
    if (!$landingCheck.Contains($Marker) -or !$landingCheck.Contains('fetchDiseases') -or !$landingCheck.Contains('useAuthStore')) { throw "Landing page verification failed." }
    if (!$navCheck.Contains($NavMarker) -or !$navCheck.Contains('auth.logout') -or !$navCheck.Contains('aria-controls="ohn-mobile-navigation"')) { throw "Navigation verification failed." }
    $globalCssCheck = [System.IO.File]::ReadAllText($MainCss)
    if (!$globalCssCheck.Contains($FoundationMarker)) { throw "Design foundation marker missing." }

    Set-Location $Frontend
    Write-Host "`nRunning frontend production build..." -ForegroundColor Cyan
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend production build failed." }

    Write-Host "`nLANDING PAGE: PASS" -ForegroundColor Green
    Write-Host "NAVIGATION: PASS" -ForegroundColor Green
    Write-Host "DESIGN FOUNDATION: PASS" -ForegroundColor Green
    Write-Host "PRODUCTION BUILD: PASS" -ForegroundColor Green
    Write-Host "`nBackups:" -ForegroundColor Cyan
    foreach ($file in $Backups.Keys) { Write-Host "  $($Backups[$file])" }
}
catch {
    Write-Warning "Patch/build failed. Restoring original frontend files from timestamped backups."
    foreach ($file in $Backups.Keys) {
        if (Test-Path $Backups[$file]) { Copy-Item -LiteralPath $Backups[$file] -Destination $file -Force }
    }
    throw
}
