param(
    [string]$Frontend = "C:\Mir\OneHealthNet\OneHealthNet System\frontend"
)

$ErrorActionPreference = 'Stop'
$Utf8 = New-Object System.Text.UTF8Encoding($false)

function Read-Text([string]$Path) {
    return [System.IO.File]::ReadAllText($Path).Replace("`r`n", "`n")
}
function Write-Text([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, $Utf8)
}
function Replace-TopLevelTemplate([string]$Text, [string]$NewTemplate, [string]$Label) {
    $start = $Text.IndexOf('<template>')
    if ($start -lt 0) { throw "${Label}: opening template block not found." }
    $tail = $Text.Substring($start)
    $tags = [regex]::Matches($tail, '</?template\b[^>]*>')
    $depth = 0
    $end = -1
    foreach ($tag in $tags) {
        if ($tag.Value.StartsWith('</')) { $depth-- } else { $depth++ }
        if ($depth -eq 0) { $end = $start + $tag.Index + $tag.Length; break }
    }
    if ($end -lt 0) { throw "${Label}: could not find the end of the top-level template block." }
    return $Text.Substring(0, $start) + $NewTemplate + $Text.Substring($end)
}
function Add-BeforeScriptEnd([string]$Text, [string]$Block, [string]$Label) {
    if ($Text.Contains($Block.Trim())) { return $Text }
    $end = $Text.IndexOf('</script>')
    if ($end -lt 0) { throw "${Label}: script closing tag not found." }
    return $Text.Substring(0, $end) + "`n" + $Block + "`n" + $Text.Substring($end)
}
function Replace-Exact([string]$Text, [string]$Old, [string]$New, [string]$Label) {
    if (-not $Text.Contains($Old)) { throw "${Label}: expected source marker not found. No files after this preflight should be edited." }
    return $Text.Replace($Old, $New)
}

# -----------------------------------------------------------------------------
# 0. PREFLIGHT
# -----------------------------------------------------------------------------
$Required = @(
    'package.json','index.html','src\main.js','src\App.vue',
    'src\views\LandingPage.vue','src\views\AssessmentPage.vue',
    'src\views\ResultsPage.vue','src\views\ProgressPage.vue',
    'src\views\RecommendationsPage.vue','src\views\DiseaseDetailPage.vue',
    'src\views\ProfilePage.vue','src\views\SettingsPage.vue',
    'src\views\LoginPage.vue','src\views\RegisterPage.vue',
    'src\views\HowItWorksPage.vue','src\components\NavBar.vue'
)
foreach ($relative in $Required) {
    $path = Join-Path $Frontend $relative
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Required file missing: $path" }
}
$Package = Get-Content -LiteralPath (Join-Path $Frontend 'package.json') -Raw | ConvertFrom-Json
if (-not $Package.dependencies.vue -or -not $Package.dependencies.'vue-router' -or -not $Package.dependencies.pinia) {
    throw 'This patch expects the current Vue 3 / Vue Router / Pinia frontend.'
}
$LandingPath = Join-Path $Frontend 'src\views\LandingPage.vue'
$LandingCurrent = Read-Text $LandingPath
if (-not ($LandingCurrent.Contains('ONEHEALTHNET LANDING HERO V3') -or $LandingCurrent.Contains('landing-v3'))) {
    throw 'LandingPage.vue does not match the installed Aurora V3/V4 landing page. No files changed.'
}
$ResultsCurrent = Read-Text (Join-Path $Frontend 'src\views\ResultsPage.vue')
if (-not ($ResultsCurrent.Contains('store.sortedResults') -and $ResultsCurrent.Contains('RiskGauge'))) {
    throw 'ResultsPage.vue does not match the expected saved-assessment implementation. No files changed.'
}
$AssessmentCurrent = Read-Text (Join-Path $Frontend 'src\views\AssessmentPage.vue')
if (-not ($AssessmentCurrent.Contains('currentStepData.fields') -and $AssessmentCurrent.Contains('ModelWorkflowModal'))) {
    throw 'AssessmentPage.vue does not match the expected form workflow. No files changed.'
}
$RecommendationsCurrent = Read-Text (Join-Path $Frontend 'src\views\RecommendationsPage.vue')
if (-not ($RecommendationsCurrent.Contains('generatePreparationGuide') -and $RecommendationsCurrent.Contains('screening_estimates'))) {
    throw 'RecommendationsPage.vue does not match the verified preparation guide implementation. No files changed.'
}
$ProgressCurrent = Read-Text (Join-Path $Frontend 'src\views\ProgressPage.vue')
if (-not ($ProgressCurrent.Contains('<header class="section-head">') -and $ProgressCurrent.Contains('<section class="roadmap-tools glass-panel"'))) {
    throw 'ProgressPage.vue does not match the expected roadmap/history view. No files changed.'
}
if (-not $LandingCurrent.Contains('<div class="hero-actions">')) {
    throw 'LandingPage.vue is missing the expected hero action area. No files changed.'
}
$CssPath = Join-Path $Frontend 'src\assets\styles\onehealthnet-experience-v5.css'
if (Test-Path -LiteralPath $CssPath) { throw "V5 stylesheet already exists: $CssPath. This installer will not overwrite it." }
$VideoPath = Join-Path $Frontend 'public\videos\onehealthnet-hero.mp4'
if (!(Test-Path -LiteralPath $VideoPath)) {
    Write-Warning 'Aurora video not found at public\videos\onehealthnet-hero.mp4. The fixed ambient background will use its CSS fallback until the video is installed.'
}

# -----------------------------------------------------------------------------
# 1. BACKUPS
# -----------------------------------------------------------------------------
$Stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$FilesToBackup = @(
    'index.html','src\main.js','src\App.vue','src\views\LandingPage.vue',
    'src\views\AssessmentPage.vue','src\views\ResultsPage.vue',
    'src\views\ProgressPage.vue','src\views\RecommendationsPage.vue',
    'src\views\HowItWorksPage.vue'
)
$BackupDirectory = Join-Path $Frontend ("_uiux_v5_backup_" + $Stamp)
New-Item -ItemType Directory -Path $BackupDirectory | Out-Null
foreach ($relative in $FilesToBackup) {
    $source = Join-Path $Frontend $relative
    $destination = Join-Path $BackupDirectory $relative
    $parent = Split-Path -Parent $destination
    if (!(Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    Copy-Item -LiteralPath $source -Destination $destination -Force
}
Write-Host "Backups: $BackupDirectory" -ForegroundColor Green

try {
    # -------------------------------------------------------------------------
    # 2. APP-LEVEL FIXED AURORA BACKDROP (STAYS IN VIEW WHILE SCROLLING)
    # -------------------------------------------------------------------------
    $AppPath = Join-Path $Frontend 'src\App.vue'
    $App = Read-Text $AppPath
    if (-not $App.Contains('ohn-v5-ambient-background')) {
        $AppRootReplacement = @'
<div class="app-shell" :class="{ 'app-shell--landing': route.path === '/' }">
    <div class="ohn-v5-ambient-background" aria-hidden="true">
      <video autoplay muted loop playsinline preload="metadata" tabindex="-1">
        <source src="/videos/onehealthnet-hero.mp4" type="video/mp4" />
      </video>
      <div class="ohn-v5-ambient-scrim"></div>
      <div class="ohn-v5-ambient-glow ohn-v5-ambient-glow--one"></div>
      <div class="ohn-v5-ambient-glow ohn-v5-ambient-glow--two"></div>
    </div>
'@
        $App = Replace-Exact $App '<div class="app-shell">' $AppRootReplacement 'App.vue root'
        if (-not $App.Contains('import { useRoute } from "vue-router";')) {
            $App = $App.Replace('import { watch } from "vue";', 'import { watch } from "vue";' + "`r`n" + 'import { useRoute } from "vue-router";')
        }
        if (-not $App.Contains('const route = useRoute();')) {
            $App = $App.Replace('const auth = useAuthStore();', 'const route = useRoute();' + "`r`n" + 'const auth = useAuthStore();')
        }
        Write-Text $AppPath $App
    }

    # -------------------------------------------------------------------------
    # 3. FONT SYSTEM: RESTORE BRICOLAGE DISPLAY + IBM PLEX SANS BODY
    # -------------------------------------------------------------------------
    $IndexPath = Join-Path $Frontend 'index.html'
    $Index = Read-Text $IndexPath
    $FontTag = '<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,500;12..96,600;12..96,700;12..96,800&family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap" rel="stylesheet" />'
    if ($Index -match 'fonts.googleapis.com/css2\?family=') {
        $Index = [regex]::Replace($Index, '<link[^>]+fonts\.googleapis\.com/css2\?family=[^\"]+[^>]*>', [System.Text.RegularExpressions.MatchEvaluator]{ param($m) $FontTag }, 1)
    } else {
        $Index = $Index.Replace('</head>', "    $FontTag`r`n  </head>")
    }
    Write-Text $IndexPath $Index

    # -------------------------------------------------------------------------
    # 4. LANDING HERO: PURPOSEFUL HEALTH SIGNAL MOTION (NO PRODUCT MOCKUP)
    # -------------------------------------------------------------------------
    if (-not $LandingCurrent.Contains('ohn-v5-hero-signal')) {
        $Landing = $LandingCurrent
        $signal = @'
<div class="ohn-v5-hero-signal" aria-hidden="true">
            <span class="ohn-v5-signal-label">CONNECTED HEALTH CONTEXT</span>
            <svg viewBox="0 0 420 46" preserveAspectRatio="none">
              <path class="ohn-v5-signal-track" d="M0 24 H76 L91 24 L104 13 L118 35 L133 5 L149 31 L161 24 H238 L253 24 L266 17 L279 29 L293 11 L307 24 H420" />
              <path class="ohn-v5-signal-trace" d="M0 24 H76 L91 24 L104 13 L118 35 L133 5 L149 31 L161 24 H238 L253 24 L266 17 L279 29 L293 11 L307 24 H420" />
            </svg>
          </div>
'@
        $Landing = $Landing.Replace('<div class="hero-actions">', $signal + '<div class="hero-actions">')
        Write-Text $LandingPath $Landing
    }

    # -------------------------------------------------------------------------
    # 5. ASSESSMENT UX: CONTEXT RAIL + FOCUSED FORM WORKSPACE
    # -------------------------------------------------------------------------
    $AssessmentPath = Join-Path $Frontend 'src\views\AssessmentPage.vue'
    $Assessment = Read-Text $AssessmentPath
    if (-not $Assessment.Contains('ohn-v5-assessment-layout')) {
        $AssessmentOpenReplacement = @'
<div class="container assessment-inner ohn-v5-assessment-inner">
      <header class="ohn-v5-page-heading ohn-v5-assessment-heading">
        <div>
          <span class="eyebrow">PERSONAL HEALTH CHECK-IN</span>
          <h1>Build your health context.</h1>
          <p>Enter what you know, review any extracted values, and leave unknown fields blank. Your saved answers become the context for your research-stage screening summary.</p>
        </div>
        <div class="ohn-v5-heading-badge"><span class="ohn-v5-live-dot"></span> Private account workflow</div>
      </header>
      <div class="ohn-v5-assessment-layout">
        <aside class="ohn-v5-assessment-rail">
          <section class="ohn-v5-rail-card ohn-v5-assessment-progress-card">
            <span class="eyebrow">YOUR PROGRESS</span>
            <div class="ohn-v5-progress-ring" :style="{ '--ohn-progress': progressPct + '%' }">
              <div><strong>{{ Math.round(progressPct) }}%</strong><small>steps</small></div>
            </div>
            <strong class="ohn-v5-rail-step">Step {{ currentStep + 1 }} of {{ FORM_STEPS.length }}</strong>
            <p>{{ currentStepData.title }}</p>
          </section>
          <section class="ohn-v5-rail-card">
            <span class="ohn-v5-rail-icon">01</span>
            <h3>Enter what you know</h3>
            <p>Use values from records when available. Do not guess a measurement to fill a blank.</p>
          </section>
          <section class="ohn-v5-rail-card">
            <span class="ohn-v5-rail-icon">02</span>
            <h3>Review before saving</h3>
            <p>Document-extracted values are suggestions. Check each value and its unit before submission.</p>
          </section>
          <section class="ohn-v5-rail-note">
            <strong>Research-stage screening</strong>
            <p>Results are estimates, not diagnoses. A healthcare professional makes clinical decisions.</p>
          </section>
        </aside>
        <div class="ohn-v5-assessment-main">
'@
        $Assessment = Replace-Exact $Assessment '<div class="container assessment-inner">' $AssessmentOpenReplacement 'AssessmentPage wrapper'
        $closeMarker = @'
      </div>
    </div>

    <ModelWorkflowModal
'@
        $closeReplacement = @'
      </div>
        </div>
      </div>
    </div>

    <ModelWorkflowModal
'@
        $Assessment = Replace-Exact $Assessment $closeMarker $closeReplacement 'AssessmentPage closing wrapper'
        $DuplicateProgressRow = @'
      <div class="progress-row">
        <span class="eyebrow">Step {{ currentStep + 1 }} of {{ FORM_STEPS.length }}</span>
        <div class="progress-track"><div class="progress-fill" :style="{ width: progressPct + '%' }" /></div>
      </div>
'@
        $Assessment = $Assessment.Replace($DuplicateProgressRow, '')
        Write-Text $AssessmentPath $Assessment
    }

    # -------------------------------------------------------------------------
    # 6. RESULTS UX: SNAPSHOT SUMMARY + FILTERABLE DISEASE GRID
    # -------------------------------------------------------------------------
    $ResultsPath = Join-Path $Frontend 'src\views\ResultsPage.vue'
    $Results = Read-Text $ResultsPath
    $ResultsTemplate = @'
<template>
  <div class="section ohn-v5-page ohn-v5-results-page">
    <div class="container ohn-v5-page-container">
      <div v-if="store.loadingSaved" class="ohn-v5-state-card" role="status">
        <span class="ohn-v5-loading-orbit"></span><h2>Loading your saved screening snapshot</h2>
        <p>Retrieving the assessment linked to your account.</p>
      </div>
      <div v-else-if="!store.hasResults" class="ohn-v5-state-card">
        <span class="ohn-v5-state-icon">＋</span><span class="eyebrow">YOUR HEALTH PROFILE STARTS HERE</span>
        <h2>No saved screening snapshot yet</h2><p>Complete an assessment to create your first saved screening record.</p>
        <router-link to="/assessment" class="btn btn-primary">Start an assessment</router-link>
      </div>
      <template v-else>
        <header class="ohn-v5-page-heading ohn-v5-results-heading">
          <div>
            <span class="eyebrow">SAVED SCREENING SNAPSHOT · {{ formatDate(store.assessmentCreatedAt) }}</span>
            <h1>Your screening <span class="gradient-text-animated">overview.</span></h1>
            <p>Review the seven model estimates, see which recorded inputs influenced each output, and open a disease detail for more context.</p>
          </div>
          <div class="ohn-v5-heading-actions">
            <router-link to="/recommendations" class="btn btn-primary">Prepare for a visit <span aria-hidden="true">↗</span></router-link>
            <router-link to="/progress" class="btn btn-ghost">View history</router-link>
          </div>
        </header>

        <div class="ohn-v5-metric-grid ohn-v5-results-metrics">
          <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">07</span><div><strong>{{ store.sortedResults.length }}</strong><span>Screening areas</span></div><small>Current model scope</small></article>
          <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">✓</span><div><strong>{{ availableResultCount }}</strong><span>Estimates available</span></div><small>Saved with this assessment</small></article>
          <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">◷</span><div><strong>{{ formatDate(store.assessmentCreatedAt, true) }}</strong><span>Assessment date</span></div><small>Snapshot timestamp</small></article>
        </div>

        <section class="ohn-v5-results-section" aria-labelledby="results-section-title">
          <div class="ohn-v5-section-heading-row">
            <div><span class="eyebrow">YOUR MODEL OUTPUTS</span><h2 id="results-section-title">Explore screening areas</h2><p>Choose a band to focus the list. The filter changes how results are displayed, not the underlying estimates.</p></div>
            <span class="ohn-v5-result-count">{{ filteredResults.length }} of {{ store.sortedResults.length }} shown</span>
          </div>
          <div class="ohn-v5-filter-bar" role="group" aria-label="Filter screening estimates by band">
            <button v-for="filter in resultFilters" :key="filter.key" type="button" :class="{ active: activeFilter === filter.key }" :aria-pressed="activeFilter === filter.key" @click="activeFilter = filter.key">
              {{ filter.label }} <span>{{ filterCounts[filter.key] }}</span>
            </button>
          </div>

          <div v-if="!filteredResults.length" class="ohn-v5-state-card ohn-v5-filter-empty"><h3>No results in this band</h3><p>Choose another filter to view the saved estimates.</p></div>
          <div v-else class="ohn-v5-results-grid">
            <TiltCard v-for="result in filteredResults" :key="result.disease">
              <article class="ohn-v5-result-card glass-panel" :class="{ 'is-unavailable': result.risk === null }">
                <div class="ohn-v5-result-card-top"><span class="ohn-v5-result-kicker">SCREENING ESTIMATE</span><span class="ohn-v5-band-pill" :class="`band-${riskGroup(result)}`">{{ result.level || 'Unavailable' }}</span></div>
                <router-link :to="{ path: `/disease/${result.disease}`, query: store.assessmentId ? { assessment: store.assessmentId } : {} }" class="ohn-v5-result-link">
                  <RiskGauge v-if="result.risk !== null" :risk="result.risk" :level="result.level" />
                  <div v-else class="ohn-v5-unavailable-gauge">—</div>
                  <h3>{{ result.name }}</h3>
                  <p v-if="result.risk === null" class="ohn-v5-unavailable-text">No estimate returned for this area.</p>
                </router-link>
                <div v-if="result.top_factors?.length" class="ohn-v5-factor-block"><span>TOP MODEL SIGNALS</span><div class="ohn-v5-factor-list"><span v-for="factor in result.top_factors.slice(0, 3)" :key="factor">{{ factor }}</span></div></div>
                <div class="ohn-v5-result-actions">
                  <router-link :to="{ path: `/disease/${result.disease}`, query: store.assessmentId ? { assessment: store.assessmentId } : {} }">Explore details <span aria-hidden="true">→</span></router-link>
                  <button v-if="result.risk !== null" type="button" @click="openPanel(result)">Prepare</button>
                </div>
              </article>
            </TiltCard>
          </div>
        </section>

        <section class="ohn-v5-interpretation-panel">
          <div class="ohn-v5-interpretation-mark">i</div>
          <div><strong>How to read this page</strong><p>These are research-stage model screening estimates, not diagnoses or calibrated measures of clinical certainty. Model-attribution signals describe how recorded inputs influenced an output; they do not show causes or independently establish a test indication.</p></div>
          <router-link to="/how-it-works">Understand the method <span aria-hidden="true">↗</span></router-link>
        </section>
        <p v-if="store.error" class="error-text" role="alert">{{ store.error }}</p>
      </template>
    </div>
    <NextStepsPanel v-if="activeDisease" :open="panelOpen" :assessment-id="store.assessmentId" :disease-id="activeDisease.disease" :disease-name="activeDisease.name" @close="panelOpen = false" />
  </div>
</template>
'@
    $Results = Replace-TopLevelTemplate $Results $ResultsTemplate 'ResultsPage'
    if ($Results -notmatch 'const activeFilter\s*=') {
        $Results = $Results.Replace('import { onMounted, ref, watch } from "vue";', 'import { computed, onMounted, ref, watch } from "vue";')
        $ResultsHelpers = @'
const activeFilter = ref("all");
const resultFilters = [
  { key: "all", label: "All estimates" },
  { key: "low", label: "Low" },
  { key: "moderate", label: "Moderate" },
  { key: "elevated", label: "High / very high" },
  { key: "unavailable", label: "Unavailable" },
];
function riskGroup(result) {
  const level = String(result?.level || "").toLowerCase().replace(/[_-]+/g, " ").trim();
  if (result?.risk === null || result?.risk === undefined) return "unavailable";
  if (level.includes("very high") || level === "high" || level === "elevated") return "elevated";
  if (level === "moderate" || level === "medium") return "moderate";
  if (level === "low") return "low";
  return "unavailable";
}
const availableResultCount = computed(() => store.sortedResults.filter((item) => item.risk !== null && item.risk !== undefined).length);
const filterCounts = computed(() => {
  const rows = store.sortedResults || [];
  return {
    all: rows.length,
    low: rows.filter((item) => riskGroup(item) === "low").length,
    moderate: rows.filter((item) => riskGroup(item) === "moderate").length,
    elevated: rows.filter((item) => riskGroup(item) === "elevated").length,
    unavailable: rows.filter((item) => riskGroup(item) === "unavailable").length,
  };
});
const filteredResults = computed(() => activeFilter.value === "all"
  ? store.sortedResults
  : store.sortedResults.filter((item) => riskGroup(item) === activeFilter.value));
'@
        $Results = Add-BeforeScriptEnd $Results $ResultsHelpers 'ResultsPage helpers'
    }
    $Results = $Results.Replace('function formatDate(value) { if (!value) return "Saved"; const date = new Date(value); return Number.isNaN(date.getTime()) ? "Saved" : date.toLocaleString(); }', 'function formatDate(value, compact = false) { if (!value) return "Saved"; const date = new Date(value); if (Number.isNaN(date.getTime())) return "Saved"; return compact ? date.toLocaleDateString() : date.toLocaleString(); }')
    Write-Text $ResultsPath $Results

    # -------------------------------------------------------------------------
    # 7. PROGRESS UX: OVERVIEW METRICS + IN-PAGE WAYFINDING
    # -------------------------------------------------------------------------
    $ProgressPath = Join-Path $Frontend 'src\views\ProgressPage.vue'
    $Progress = Read-Text $ProgressPath
    if (-not $Progress.Contains('ohn-v5-progress-overview')) {
        $Progress = Replace-Exact $Progress '<div class="container">' '<div class="container ohn-v5-page-container ohn-v5-progress-container">' 'Progress page container'
        $ProgressOverviewBlock = @'
      <div class="ohn-v5-progress-overview">
        <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">◷</span><div><strong>{{ assessmentCount }}</strong><span>Saved assessments</span></div><small>History in your account</small></article>
        <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">◎</span><div><strong>{{ activeRoadmapCount }}</strong><span>Active roadmaps</span></div><small>Personal checklists</small></article>
        <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">✓</span><div><strong>{{ completedTaskCount }} / {{ totalTaskCount }}</strong><span>Tasks completed</span></div><small>Browser-saved progress</small></article>
        <article class="ohn-v5-metric-card"><span class="ohn-v5-metric-icon">↗</span><div><strong>{{ progressStore.completionPct }}%</strong><span>Checklist completion</span></div><small>Across current roadmaps</small></article>
      </div>
      <nav class="ohn-v5-section-nav" aria-label="Progress page sections">
        <a href="#roadmaps">My roadmaps</a><a href="#screening-history">Screening history</a><a href="#progress-limitations">Storage and limitations</a>
      </nav>
'@
        $ProgressHeaderMarker = @'
</header>

      <section class="roadmap-tools glass-panel" aria-labelledby="add-roadmap-heading">
'@
        $ProgressHeaderReplacement = '</header>' + "`n`n" + $ProgressOverviewBlock + '      <section class="roadmap-tools glass-panel" aria-labelledby="add-roadmap-heading">' + "`n"
        $Progress = Replace-Exact $Progress $ProgressHeaderMarker $ProgressHeaderReplacement 'Progress page overview placement'
        $Progress = $Progress.Replace('<section class="roadmap-tools glass-panel"', '<section id="roadmaps" class="roadmap-tools glass-panel"')
        $Progress = $Progress.Replace('<section class="history-section">', '<section id="screening-history" class="history-section">')
        $Progress = $Progress.Replace('<section class="awareness-panel glass-panel">', '<section id="progress-limitations" class="awareness-panel glass-panel">')
    }
    if (-not $Progress.Contains('const totalTaskCount = computed')) {
        $ProgressHelpers = @'
const totalTaskCount = computed(() => progressStore.roadmaps.reduce((sum, roadmap) => sum + roadmap.items.length, 0));
const completedTaskCount = computed(() => progressStore.roadmaps.reduce((sum, roadmap) => sum + roadmap.completedCount, 0));
const activeRoadmapCount = computed(() => progressStore.roadmaps.length);
const assessmentCount = computed(() => progressStore.assessmentHistory.length);
'@
        $Progress = Add-BeforeScriptEnd $Progress $ProgressHelpers 'ProgressPage summary metrics'
    }
    Write-Text $ProgressPath $Progress

    # -------------------------------------------------------------------------
    # 8. PREPARATION UX: DOCTOR-VISIT WORKSPACE, PRINTABLE BRIEF, SECTION NAV
    # -------------------------------------------------------------------------
    $RecommendationsPath = Join-Path $Frontend 'src\views\RecommendationsPage.vue'
    $Recommendations = Read-Text $RecommendationsPath
    $RecommendationsTemplate = @'
<template>
  <section class="section ohn-v5-page ohn-v5-preparation-page">
    <div class="container ohn-v5-page-container">
      <header class="ohn-v5-page-heading ohn-v5-prep-heading">
        <div><span class="eyebrow">CONSULTATION WORKSPACE</span><h1>Prepare for a more useful <span class="gradient-text-animated">health conversation.</span></h1>
          <p>Bring your saved screening context, recorded measurements and questions together before speaking with a healthcare professional.</p></div>
        <div class="ohn-v5-heading-actions"><router-link to="/results" class="btn btn-ghost">View results</router-link><button v-if="guide && !guideLoading" type="button" class="btn btn-primary" @click="printBrief">Print / Save PDF <span aria-hidden="true">↗</span></button></div>
      </header>

      <div v-if="loading" class="ohn-v5-state-card" role="status"><span class="ohn-v5-loading-orbit"></span><h2>Loading your saved health context</h2><p>Checking your assessment history.</p></div>
      <div v-else-if="error" class="ohn-v5-state-card ohn-v5-error-state" role="alert"><span class="ohn-v5-state-icon">!</span><h2>We couldn't load your saved context</h2><p>{{ error }}</p><button class="btn btn-primary" type="button" @click="loadPage">Try again</button></div>
      <div v-else-if="!history.length" class="ohn-v5-state-card"><span class="ohn-v5-state-icon">＋</span><h2>No saved assessment is available</h2><p>Complete an assessment first. Your preparation workspace will then use the information saved with that assessment.</p><router-link to="/assessment" class="btn btn-primary">Complete an assessment</router-link></div>
      <section v-else-if="guideLoading" class="ohn-v5-generating-state" aria-live="polite"><span class="ohn-v5-loading-orbit"></span><div><span class="eyebrow">LOCAL PREPARATION ENGINE</span><h2>Organising your consultation brief</h2><p>Your saved assessment has loaded. Qwen is preparing plain-language sections from the recorded context. This can take a little time.</p><div class="ohn-v5-loading-track"><span></span></div></div></section>
      <template v-else-if="guide">
        <div class="ohn-v5-prep-workspace">
          <aside class="ohn-v5-prep-rail">
            <div class="ohn-v5-prep-rail-card">
              <span class="eyebrow">YOUR BRIEF</span>
              <strong>{{ guide.ai_generated ? 'AI educational draft' : 'Preparation summary' }}</strong>
              <span class="ohn-v5-status-dot" :class="guide.ai_generated ? 'is-ai' : 'is-fallback'"></span>
              <p>{{ guide.ai_generated ? 'Generated locally with Qwen.' : 'Using saved data and built-in prompts.' }}</p>
              <div class="ohn-v5-brief-meta"><span>Assessment</span><strong>{{ history[0] ? formatDate(history[0].created_at) : 'Saved' }}</strong></div>
              <div class="ohn-v5-brief-meta"><span>Screening areas</span><strong>{{ guide.screening_estimates?.length || 0 }}</strong></div>
            </div>
            <nav class="ohn-v5-prep-index" aria-label="Preparation brief sections">
              <span class="eyebrow">ON THIS PAGE</span>
              <a href="#prep-overview">Overview</a><a href="#prep-screening">Screening profile</a><a href="#prep-guidance">Visit preparation</a><a href="#prep-progress">Personal progress</a><a href="#prep-evidence">Evidence topics</a>
            </nav>
            <div class="ohn-v5-prep-rail-note"><strong>Keep the clinician in the loop</strong><p>This brief is a discussion aid. It does not diagnose, order tests or prescribe treatment.</p></div>
          </aside>

          <div class="ohn-v5-prep-main" id="prep-overview">
            <section class="ohn-v5-prep-report glass-panel">
              <div class="ohn-v5-report-header">
                <div><span class="eyebrow">BASED ON YOUR LATEST SAVED ASSESSMENT</span><h2>Your preparation brief</h2><p>Personal health context for a more focused consultation.</p></div>
                <span v-if="guide.ai_generated" class="ohn-v5-ai-badge"><span class="ohn-v5-live-dot"></span> Local AI · educational draft</span>
                <span v-else class="ohn-v5-fallback-badge">Static preparation summary</span>
              </div>
              <div class="ohn-v5-report-disclaimer">{{ guide.disclaimer || 'Educational preparation only. Discuss your circumstances with a qualified healthcare professional.' }}</div>
              <p v-if="guide.message" class="ohn-v5-report-status">{{ guide.message }}</p>
              <div class="ohn-v5-overview-copy"><span class="eyebrow">IN PLAIN LANGUAGE</span><p>{{ guide.overall_overview || 'This brief organises your saved screening information and recorded context.' }}</p></div>

              <details v-if="guide.recorded_measurements?.length" class="ohn-v5-measurements" open>
                <summary><span><strong>Measurements recorded</strong><small>{{ guide.recorded_measurements.length }} values from this assessment</small></span><span class="ohn-v5-summary-chevron">⌄</span></summary>
                <div class="ohn-v5-measurement-grid"><div v-for="measurement in guide.recorded_measurements" :key="measurement.field"><span>{{ measurement.label }}</span><strong>{{ measurement.value }}{{ measurement.unit ? ` ${measurement.unit}` : '' }}</strong></div></div>
              </details>
            </section>

            <section id="prep-screening" class="ohn-v5-prep-section">
              <div class="ohn-v5-section-heading-row"><div><span class="eyebrow">SAVED MODEL OUTPUTS</span><h2>What your screening profile shows</h2><p>Each estimate is shown with the recorded signals available for that assessment.</p></div><span class="ohn-v5-result-count">{{ guide.screening_estimates?.length || 0 }} areas</span></div>
              <div class="ohn-v5-screening-grid">
                <article v-for="estimate in guide.screening_estimates || []" :key="estimate.disease_key" class="ohn-v5-screening-card">
                  <div class="ohn-v5-screening-card-head"><h3>{{ estimate.disease }}</h3><span>{{ estimate.probability_percent === null ? '—' : `${estimate.probability_percent}%` }}</span></div>
                  <div class="ohn-v5-score-track" role="presentation"><span :style="{ width: `${Math.max(0, Math.min(100, Number(estimate.probability_percent) || 0))}%` }"></span></div>
                  <span class="ohn-v5-screening-band">{{ estimate.screening_band }} · research-stage estimate</span>
                  <p>{{ explanationFor(estimate.disease_key) || 'Interpret this estimate alongside available health history and a qualified clinical assessment.' }}</p>
                  <div v-if="estimate.model_signals?.length" class="ohn-v5-signal-chips"><span v-for="signal in estimate.model_signals" :key="`${estimate.disease_key}-${signal.feature}`">{{ signal.feature }} · {{ signal.direction === 'increases_model_estimate' ? 'higher signal' : 'lower signal' }}</span></div>
                  <router-link :to="{ path: `/disease/${estimate.disease_key}`, query: history[0]?.id ? { assessment: history[0].id } : {} }" class="ohn-v5-card-link">Explore model details <span aria-hidden="true">→</span></router-link>
                </article>
              </div>
              <p class="ohn-v5-attribution-caveat">Model attribution describes how recorded inputs influenced a model estimate. It does not establish causation, a diagnosis or an indication for a test.</p>
            </section>

            <section id="prep-guidance" class="ohn-v5-prep-section">
              <div class="ohn-v5-section-heading-row"><div><span class="eyebrow">BEFORE YOUR APPOINTMENT</span><h2>Prepare for the conversation</h2><p>Use these prompts to organise information and questions you may want to discuss.</p></div></div>
              <div class="ohn-v5-guidance-grid">
                <article class="ohn-v5-guidance-card"><span class="ohn-v5-guidance-icon">01</span><h3>Preparation tips</h3><ul><li v-for="(item, index) in guide.preparation_tips || []" :key="`tip-${index}`">{{ item }}</li></ul><p v-if="!guide.preparation_tips?.length" class="ohn-v5-muted">No additional preparation tips were generated.</p></article>
                <article class="ohn-v5-guidance-card"><span class="ohn-v5-guidance-icon">02</span><h3>Information to bring</h3><ul><li v-for="(item, index) in guide.bring_to_appointment || []" :key="`bring-${index}`">{{ item }}</li></ul><p v-if="!guide.bring_to_appointment?.length" class="ohn-v5-muted">Add relevant records or reports when available.</p></article>
                <article class="ohn-v5-guidance-card"><span class="ohn-v5-guidance-icon">03</span><h3>Questions for your clinician</h3><ul><li v-for="(item, index) in guide.questions_for_clinician || []" :key="`question-${index}`">{{ item }}</li></ul><p v-if="!guide.questions_for_clinician?.length" class="ohn-v5-muted">No additional questions were generated.</p></article>
              </div>
              <section v-if="guide.not_entered?.length" class="ohn-v5-missing-panel"><div><span class="eyebrow">DATA COMPLETENESS</span><h3>Information not entered</h3><p>These fields were blank in this assessment. This does not mean you need to obtain them.</p></div><div class="ohn-v5-missing-tags"><span v-for="field in guide.not_entered" :key="field">{{ field }}</span></div></section>
            </section>

            <section v-if="roadmapSummaries.length" id="prep-progress" class="ohn-v5-prep-section">
              <div class="ohn-v5-section-heading-row"><div><span class="eyebrow">YOUR PERSONAL ORGANISATION</span><h2>Preparation progress</h2><p>Tasks saved in your local account workspace.</p></div><router-link to="/progress" class="ohn-v5-inline-link">Manage roadmaps →</router-link></div>
              <div class="ohn-v5-roadmap-summary-grid"><article v-for="roadmap in roadmapSummaries" :key="roadmap.diseaseId" class="ohn-v5-roadmap-summary"><div><strong>{{ roadmap.title }}</strong><span>{{ roadmap.completionPct }}%</span></div><div class="ohn-v5-score-track"><span :style="{ width: `${roadmap.completionPct}%` }"></span></div><small>{{ roadmap.completedCount }} completed · {{ roadmap.remainingCount }} remaining</small></article></div>
            </section>

            <section id="prep-evidence" class="ohn-v5-prep-section ohn-v5-evidence-section">
              <div class="ohn-v5-section-heading-row"><div><span class="eyebrow">REVIEWED KNOWLEDGE ONLY</span><h2>Evidence-linked discussion topics</h2><p>Only clinician-approved rules and excerpts appear here. Experimental research candidates are not promoted into patient-facing guidance.</p></div><span class="ohn-v5-result-count">{{ cards.length }} topics</span></div>
              <div v-if="!cards.length" class="ohn-v5-evidence-empty"><span class="ohn-v5-evidence-icon">⌕</span><div><strong>No approved evidence-linked topics available</strong><p>{{ emptyMessage }}</p></div></div>
              <div v-else class="ohn-v5-evidence-grid"><article v-for="card in cards" :key="card.key" class="ohn-v5-evidence-card"><div class="ohn-v5-evidence-meta"><span>{{ card.diseaseName }}</span><span>{{ formatDate(card.date) }}</span></div><span class="ohn-v5-evidence-category">{{ card.item.category.replaceAll('_', ' ') }}</span><h3>{{ card.item.title }}</h3><p>{{ card.item.explanation }}</p><p v-if="card.item.triggering_features?.length" class="ohn-v5-muted">Matched model signals: {{ card.item.triggering_features.map((row) => `${row.feature_name} (${row.direction})`).join(', ') }}</p><div class="ohn-v5-evidence-review">Discussion topic only. Not a test order, diagnosis or treatment instruction.</div><div v-for="source in card.item.evidence" :key="source.excerpt_id" class="ohn-v5-source"><strong>{{ source.source_title }}</strong><small>{{ source.issuing_organization }} · {{ source.version }} · {{ source.jurisdiction }} · {{ source.page_reference || 'Page not specified' }}</small><p>{{ source.excerpt }}</p><a v-if="source.source_url" :href="source.source_url" target="_blank" rel="noopener noreferrer">Open source document ↗</a></div></article></div>
            </section>
          </div>
        </div>
      </template>
    </div>
  </section>
</template>
'@
    $Recommendations = Replace-TopLevelTemplate $Recommendations $RecommendationsTemplate 'RecommendationsPage'
    if (-not $Recommendations.Contains('const roadmapSummaries = computed')) {
        $RoadmapHelper = @'
const roadmapSummaries = computed(() => progressStore.roadmaps || []);
'@
        $Recommendations = Add-BeforeScriptEnd $Recommendations $RoadmapHelper 'RecommendationsPage roadmap helper'
    }
    if (-not $Recommendations.Contains('function printBrief()')) {
        $PrintHelper = @'
function printBrief() {
  if (typeof window !== "undefined") window.print();
}
'@
        $Recommendations = Add-BeforeScriptEnd $Recommendations $PrintHelper 'RecommendationsPage print helper'
    }
    Write-Text $RecommendationsPath $Recommendations

    # -------------------------------------------------------------------------
    # 9. HOW IT WORKS: STORY-LED STEPS AND CLEAR EXPECTATIONS
    # -------------------------------------------------------------------------
    $HowPath = Join-Path $Frontend 'src\views\HowItWorksPage.vue'
    $How = Read-Text $HowPath
    $HowTemplate = @'
<template>
  <section class="section ohn-v5-page ohn-v5-how-page">
    <div class="container ohn-v5-page-container">
      <header class="ohn-v5-page-heading ohn-v5-how-heading"><div><span class="eyebrow">THE ONEHEALTHNET JOURNEY</span><h1>From health details to a <span class="gradient-text-animated">better conversation.</span></h1><p>OneHealthNet connects structured screening, saved context and consultation preparation in one patient-centred experience.</p></div><router-link to="/register" class="btn btn-primary">Get started →</router-link></header>
      <div class="ohn-v5-how-timeline">
        <article class="ohn-v5-how-step"><div class="ohn-v5-how-marker">01</div><div class="ohn-v5-how-content"><span class="eyebrow">CAPTURE</span><h2>Bring your information together</h2><p>Enter relevant background, symptoms, measurements and available laboratory values. Document extraction can reduce manual entry, but every extracted value should be reviewed before submission.</p><router-link to="/assessment">Explore the assessment →</router-link></div><div class="ohn-v5-how-aside"><strong>Patient-reported context</strong><span>Measurements · history · available records</span></div></article>
        <article class="ohn-v5-how-step"><div class="ohn-v5-how-marker">02</div><div class="ohn-v5-how-content"><span class="eyebrow">REVIEW</span><h2>Understand the screening picture</h2><p>The research-stage model produces estimates across seven chronic-health areas. Model-attribution signals describe input sensitivity; they do not prove causes or establish a diagnosis.</p><router-link to="/results">See the results experience →</router-link></div><div class="ohn-v5-how-aside"><strong>Seven model outputs</strong><span>Estimates · bands · attribution context</span></div></article>
        <article class="ohn-v5-how-step"><div class="ohn-v5-how-marker">03</div><div class="ohn-v5-how-content"><span class="eyebrow">ORGANISE</span><h2>Prepare for a healthcare visit</h2><p>The preparation workspace organises saved measurements, screening context, discussion prompts and relevant reviewed material when available. AI-generated language is educational and should be checked with a professional.</p><router-link to="/recommendations">Open appointment preparation →</router-link></div><div class="ohn-v5-how-aside"><strong>Consultation preparation</strong><span>What to bring · questions · missing context</span></div></article>
        <article class="ohn-v5-how-step"><div class="ohn-v5-how-marker">04</div><div class="ohn-v5-how-content"><span class="eyebrow">CONTINUE</span><h2>Keep track of your own journey</h2><p>Saved assessment snapshots and personal preparation checklists help you organise information over time. Changes in model estimates should not be interpreted as confirmed changes in health status.</p><router-link to="/progress">View progress and history →</router-link></div><div class="ohn-v5-how-aside"><strong>Personal organisation</strong><span>Snapshots · roadmaps · task progress</span></div></article>
      </div>
      <section class="ohn-v5-how-safety"><span class="ohn-v5-how-safety-icon">i</span><div><strong>Professional care remains central.</strong><p>OneHealthNet is a development/research prototype, not an emergency service or clinically validated diagnostic system. It does not diagnose, prescribe, order tests or replace a healthcare professional.</p></div></section>
    </div>
  </section>
</template>
'@
    $How = Replace-TopLevelTemplate $How $HowTemplate 'HowItWorksPage'
    Write-Text $HowPath $How

    # -------------------------------------------------------------------------
    # 10. GLOBAL PRODUCT EXPERIENCE DESIGN SYSTEM + PAGE-SPECIFIC UX
    # -------------------------------------------------------------------------
    $ExperienceCss = @'
/* ONEHEALTHNET PRODUCT EXPERIENCE V5 — page structure, motion and responsive UX */
:root {
  --font-display: "Bricolage Grotesque", system-ui, sans-serif;
  --font-body: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, monospace;
  --ohn-bg: #06111c;
  --ohn-panel: rgba(12, 27, 42, .86);
  --ohn-panel-soft: rgba(14, 34, 50, .68);
  --ohn-line: rgba(155, 190, 207, .15);
  --ohn-line-strong: rgba(112, 224, 207, .34);
  --ohn-text: #eef5f7;
  --ohn-muted: #a8bac5;
  --ohn-teal: #70dfcc;
  --ohn-blue: #84ccef;
  --ohn-violet: #b1a4f0;
}
html { scroll-behavior: smooth; scroll-padding-top: 112px; }
body { font-family: var(--font-body) !important; background-color: #06111c; }
#app h1, #app h2, #app h3, #app h4, #app .brand-text { font-family: var(--font-display) !important; }
#app { isolation: isolate; }
.app-shell { position: relative; isolation: isolate; background: transparent !important; min-height: 100vh; }
#app .app-shell > main { position: relative; z-index: 1; flex: 1; width: 100%; padding-top: 112px; }
.app-shell > main > .page-fade-enter-active, .app-shell > main > .page-fade-leave-active { transition: opacity .22s ease, transform .22s ease; }
.app-shell > main > .page-fade-enter-from { opacity: 0; transform: translateY(8px); }
.app-shell > main > .page-fade-leave-to { opacity: 0; transform: translateY(-5px); }
.app-shell > .nav-wrap,.app-shell > .footer { position: relative; z-index: 5; }
.ohn-v5-ambient-background { position: fixed; inset: 0; z-index: -1; overflow: hidden; pointer-events: none; background: #06111c; }
.ohn-v5-ambient-background video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center 45%; opacity: .20; filter: saturate(.78) contrast(1.06) brightness(.48); transform: scale(1.025); }
.ohn-v5-ambient-scrim { position: absolute; inset: 0; background: linear-gradient(90deg,rgba(4,13,22,.91),rgba(4,13,22,.80) 48%,rgba(4,13,22,.88)),linear-gradient(0deg,rgba(5,14,23,.94),rgba(5,14,23,.12) 52%,rgba(5,14,23,.75)); }
.ohn-v5-ambient-glow { position: absolute; width: 52vw; height: 52vw; border-radius: 50%; filter: blur(90px); opacity: .15; mix-blend-mode: screen; animation: ohn-v5-ambient-drift 32s ease-in-out infinite alternate; }
.ohn-v5-ambient-glow--one { top: -34vw; left: -18vw; background: radial-gradient(circle,rgba(46,209,190,.72),transparent 67%); }
.ohn-v5-ambient-glow--two { bottom: -39vw; right: -15vw; background: radial-gradient(circle,rgba(90,144,224,.64),transparent 68%); animation-delay: -12s; }
.app-shell--landing .ohn-v5-ambient-background video { opacity: .62; filter: saturate(.92) contrast(1.06) brightness(.68); }
.app-shell--landing .ohn-v5-ambient-scrim { background: linear-gradient(90deg,rgba(4,13,22,.85),rgba(4,13,22,.66) 48%,rgba(4,13,22,.53)),linear-gradient(0deg,rgba(5,14,23,.94),rgba(5,14,23,.04) 48%,rgba(5,14,23,.44)); }
@keyframes ohn-v5-ambient-drift { from { transform: translate3d(-2%,0,0) scale(.95); } to { transform: translate3d(4%,3%,0) scale(1.08); } }
/* The video now lives at app level so the visual stays fixed during scrolling. */
.landing-v3 { overflow: visible !important; }
.landing-v3 .hero-media { display: none !important; }
.landing-v3 .hero-section { background: transparent !important; min-height: min(850px, calc(100svh - 82px)); }
.landing-v3 .hero-copy { max-width: 760px; }
.landing-v3 .hero-title-accent { text-shadow: 0 8px 40px rgba(67,218,195,.16); }
.landing-v3 .hero-journey, .landing-v3 .journey-card, .landing-v3 .screening-card, .landing-v3 .clarity-card { backdrop-filter: blur(18px); }
.landing-v3 .journey-section, .landing-v3 .screening-section { background: linear-gradient(180deg,rgba(6,17,28,.69),rgba(6,17,28,.88)) !important; }
.landing-v3 .clarity-section { background: linear-gradient(180deg,rgba(6,17,28,.76),rgba(6,17,28,.84)); }
.landing-v3 .final-cta-section { background: linear-gradient(180deg,rgba(6,17,28,.58),rgba(6,17,28,.88)); }
.ohn-v5-hero-signal { display: flex; align-items: center; gap: 14px; width: min(390px,100%); height: 34px; margin: 20px 0 2px; opacity: .8; }
.ohn-v5-signal-label { color: #86bdbb; font: 500 .52rem var(--font-mono); letter-spacing: .12em; white-space: nowrap; }
.ohn-v5-hero-signal svg { width: 170px; height: 28px; overflow: visible; }
.ohn-v5-signal-track,.ohn-v5-signal-trace { fill: none; stroke-linecap: round; stroke-linejoin: round; }
.ohn-v5-signal-track { stroke: rgba(103,205,194,.17); stroke-width: 2; }
.ohn-v5-signal-trace { stroke: #79e4d2; stroke-width: 1.7; stroke-dasharray: 70 520; animation: ohn-v5-signal-flow 4.8s linear infinite; filter: drop-shadow(0 0 4px rgba(112,224,207,.55)); }
@keyframes ohn-v5-signal-flow { to { stroke-dashoffset: -590; } }
/* Consistent page frame */
.ohn-v5-page-container { width: min(100%, 1420px); }
.ohn-v5-page-heading { display: flex; align-items: flex-end; justify-content: space-between; gap: 30px; margin: 0 0 30px; padding: 8px 0 25px; border-bottom: 1px solid rgba(155,190,207,.12); }
.ohn-v5-page-heading > div:first-child { max-width: 780px; }
.ohn-v5-page-heading h1 { margin: 9px 0 11px; color: #f0f6f8; font-size: clamp(2.25rem,4.2vw,3.65rem); font-weight: 700; line-height: 1.04; letter-spacing: -.045em; }
.ohn-v5-page-heading p { max-width: 760px; color: #a9bbc6; font-size: .94rem; line-height: 1.75; }
.ohn-v5-heading-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.ohn-v5-heading-badge { display: inline-flex; align-items: center; gap: 9px; padding: 10px 13px; border: 1px solid var(--ohn-line); border-radius: 999px; color: #b7cad3; background: rgba(255,255,255,.025); font-size: .72rem; white-space: nowrap; }
.ohn-v5-live-dot,.ohn-v5-status-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #71dfc7; box-shadow: 0 0 0 4px rgba(112,224,207,.10),0 0 15px rgba(112,224,207,.55); }
.ohn-v5-metric-grid,.ohn-v5-progress-overview { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 13px; margin: 0 0 30px; }
.ohn-v5-metric-card { min-width: 0; display: grid; grid-template-columns: 44px minmax(0,1fr); align-items: center; column-gap: 13px; row-gap: 3px; padding: 17px 18px; border: 1px solid rgba(155,190,207,.14); border-radius: 17px; background: linear-gradient(145deg,rgba(17,39,56,.84),rgba(8,22,36,.83)); box-shadow: 0 1px 0 rgba(255,255,255,.035) inset,0 16px 42px -32px rgba(0,0,0,.8); }
.ohn-v5-metric-icon { grid-row: span 2; width: 42px; height: 42px; display: grid; place-items: center; border: 1px solid rgba(112,224,207,.19); border-radius: 13px; color: #7fe1d0; background: rgba(73,217,195,.075); font: 700 .83rem var(--font-mono); }
.ohn-v5-metric-card > div { display: flex; align-items: baseline; gap: 8px; min-width: 0; }
.ohn-v5-metric-card strong { color: #f0f6f8; font: 700 1.55rem var(--font-display); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.ohn-v5-metric-card span:not(.ohn-v5-metric-icon) { color: #c0d0d8; font-size: .77rem; font-weight: 650; }
.ohn-v5-metric-card small { color: #8099a8; font-size: .67rem; }
.ohn-v5-section-nav { display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 24px; padding: 8px; border: 1px solid rgba(155,190,207,.12); border-radius: 14px; background: rgba(8,22,35,.48); }
.ohn-v5-section-nav a { padding: 8px 13px; border-radius: 9px; color: #a9bdc8; font-size: .75rem; font-weight: 600; transition: color .2s ease,background .2s ease; }
.ohn-v5-section-nav a:hover { color: #eafaf7; background: rgba(73,217,195,.09); }
.ohn-v5-state-card { width: min(100%,700px); min-height: 230px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; margin: 36px auto; padding: 34px; border: 1px solid rgba(155,190,207,.16); border-radius: 23px; background: linear-gradient(145deg,rgba(16,36,53,.91),rgba(7,20,33,.92)); text-align: center; }
.ohn-v5-state-card h2,.ohn-v5-state-card h3 { margin: 0; color: #eff7f8; font-size: 1.35rem; }
.ohn-v5-state-card p { max-width: 520px; color: #9fb3bf; font-size: .86rem; line-height: 1.7; }
.ohn-v5-state-icon { width: 46px; height: 46px; display: grid; place-items: center; border: 1px solid rgba(112,224,207,.25); border-radius: 15px; color: #8be4d4; background: rgba(73,217,195,.09); font-size: 1.4rem; }
.ohn-v5-loading-orbit { width: 36px; height: 36px; border: 2px solid rgba(112,224,207,.18); border-top-color: #74dfce; border-radius: 50%; animation: ohn-v5-spin .95s linear infinite; }
@keyframes ohn-v5-spin { to { transform: rotate(360deg); } }
.ohn-v5-section-heading-row { display: flex; align-items: flex-end; justify-content: space-between; gap: 20px; margin: 0 0 18px; }
.ohn-v5-section-heading-row h2 { margin: 7px 0 5px; color: #edf5f7; font-size: clamp(1.45rem,2.5vw,1.9rem); font-weight: 650; }
.ohn-v5-section-heading-row p { color: #96acba; font-size: .82rem; line-height: 1.65; }
.ohn-v5-result-count { flex: 0 0 auto; padding: 7px 10px; border: 1px solid var(--ohn-line); border-radius: 999px; color: #a8bdc8; background: rgba(255,255,255,.025); font: 500 .65rem var(--font-mono); }
/* Assessment: two-column guided workspace */
#app .ohn-v5-assessment-inner { max-width: 1380px; }
.ohn-v5-assessment-layout { display: grid; grid-template-columns: 260px minmax(0,1fr); align-items: start; gap: 23px; }
.ohn-v5-assessment-rail { position: sticky; top: 105px; display: grid; gap: 12px; }
.ohn-v5-rail-card,.ohn-v5-rail-note { padding: 18px; border: 1px solid rgba(155,190,207,.14); border-radius: 17px; background: linear-gradient(145deg,rgba(15,35,51,.82),rgba(8,21,34,.86)); }
.ohn-v5-progress-ring { width: 102px; height: 102px; display: grid; place-items: center; margin: 15px auto; border-radius: 50%; background: conic-gradient(#6bdfcc var(--ohn-progress),rgba(155,190,207,.13) 0); box-shadow: 0 0 35px rgba(73,217,195,.08); }
.ohn-v5-progress-ring > div { width: 84px; height: 84px; display: flex; flex-direction: column; align-items: center; justify-content: center; border-radius: 50%; background: #0b1d2b; }
.ohn-v5-progress-ring strong { color: #eafaf6; font: 700 1.45rem var(--font-display); }
.ohn-v5-progress-ring small { color: #7e9aa8; font-size: .62rem; letter-spacing: .08em; text-transform: uppercase; }
.ohn-v5-rail-step { display: block; color: #e5f0f3; font-size: .88rem; text-align: center; }
.ohn-v5-assessment-progress-card > p { margin-top: 5px; color: #9bb0bc; font-size: .75rem; text-align: center; }
.ohn-v5-rail-icon { display: inline-grid; width: 31px; height: 31px; place-items: center; margin-bottom: 11px; border: 1px solid rgba(112,224,207,.20); border-radius: 10px; color: #7ee1d1; background: rgba(73,217,195,.07); font: 500 .65rem var(--font-mono); }
.ohn-v5-rail-card h3 { margin: 0 0 6px; color: #e4eff3; font-size: .9rem; }
.ohn-v5-rail-card p,.ohn-v5-rail-note p { color: #91a8b6; font-size: .73rem; line-height: 1.65; }
.ohn-v5-rail-note { border-color: rgba(226,183,104,.18); background: rgba(226,183,104,.045); }
.ohn-v5-rail-note strong { color: #e5c78f; font-size: .75rem; }
.ohn-v5-assessment-main { min-width: 0; }
.ohn-v5-assessment-main .form-panel { border-radius: 23px; box-shadow: 0 25px 75px -48px rgba(0,0,0,.8); }
.ohn-v5-assessment-main .steps-nav { padding: 7px; border: 1px solid rgba(155,190,207,.12); border-radius: 14px; background: rgba(7,20,33,.5); }
.ohn-v5-assessment-main .step-pill { border-radius: 10px; }
.ohn-v5-assessment-main .step-pill.active { color: #06201f; box-shadow: 0 7px 22px -15px rgba(112,224,207,.85); }
.ohn-v5-assessment-main .field-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
.ohn-v5-assessment-main .field { padding: 12px; border: 1px solid rgba(155,190,207,.10); border-radius: 13px; background: rgba(255,255,255,.018); }
.ohn-v5-assessment-main .field:focus-within { border-color: rgba(112,224,207,.42); background: rgba(73,217,195,.035); }
.ohn-v5-assessment-main .history-group { padding: 18px; border: 1px solid rgba(155,190,207,.13); border-radius: 16px; background: rgba(7,20,33,.42); }
.ohn-v5-assessment-main .history-field { background: rgba(255,255,255,.025); }
/* Results: filterable snapshot and purposeful cards */
.ohn-v5-results-heading { align-items: center; }
.ohn-v5-results-heading .ohn-v5-heading-actions { justify-content: flex-end; }
.ohn-v5-results-metrics { grid-template-columns: repeat(3,minmax(0,1fr)); }
.ohn-v5-results-section { margin-top: 12px; }
.ohn-v5-filter-bar { display: flex; flex-wrap: wrap; gap: 7px; margin: 0 0 19px; padding: 7px; border: 1px solid rgba(155,190,207,.12); border-radius: 14px; background: rgba(8,21,34,.54); }
.ohn-v5-filter-bar button { display: inline-flex; align-items: center; gap: 8px; min-height: 37px; padding: 8px 12px; border: 1px solid transparent; border-radius: 9px; color: #9db2be; background: transparent; font-size: .73rem; font-weight: 650; cursor: pointer; transition: color .18s ease,background .18s ease,border-color .18s ease; }
.ohn-v5-filter-bar button span { min-width: 19px; padding: 2px 5px; border-radius: 6px; color: #8fa6b3; background: rgba(255,255,255,.055); font: 500 .63rem var(--font-mono); text-align: center; }
.ohn-v5-filter-bar button.active { color: #e8faf5; border-color: rgba(112,224,207,.24); background: rgba(73,217,195,.11); }
.ohn-v5-results-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 15px; }
.ohn-v5-result-card { height: 100%; min-width: 0; display: flex; flex-direction: column; padding: 19px; border: 1px solid rgba(155,190,207,.15); border-radius: 19px; background: linear-gradient(150deg,rgba(16,37,54,.9),rgba(8,21,34,.91)); transition: transform .26s cubic-bezier(.2,.8,.2,1),border-color .26s ease,box-shadow .26s ease; }
.ohn-v5-result-card:hover { transform: translateY(-5px); border-color: rgba(112,224,207,.34); box-shadow: 0 22px 55px -36px rgba(73,217,195,.28),0 1px 0 rgba(255,255,255,.05) inset; }
.ohn-v5-result-card-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.ohn-v5-result-kicker { color: #7c97a6; font: 500 .56rem var(--font-mono); letter-spacing: .11em; }
.ohn-v5-band-pill { padding: 5px 8px; border: 1px solid rgba(155,190,207,.15); border-radius: 999px; color: #a9bbc5; background: rgba(255,255,255,.025); font-size: .61rem; font-weight: 650; }
.ohn-v5-band-pill.band-low { color: #85dfbb; border-color: rgba(85,213,157,.2); background: rgba(85,213,157,.06); }
.ohn-v5-band-pill.band-moderate { color: #e9ca80; border-color: rgba(233,202,128,.2); background: rgba(233,202,128,.055); }
.ohn-v5-band-pill.band-elevated { color: #f0a68a; border-color: rgba(240,166,138,.2); background: rgba(240,166,138,.06); }
.ohn-v5-result-link { display: flex; flex-direction: column; align-items: center; gap: 9px; padding: 12px 0; text-align: center; }
.ohn-v5-result-link h3 { color: #eaf3f6; font-size: .98rem; font-weight: 700; }
.ohn-v5-unavailable-gauge { width: 104px; height: 104px; display: grid; place-items: center; border: 1px dashed rgba(155,190,207,.25); border-radius: 50%; color: #8da2ae; font-size: 2rem; }
.ohn-v5-unavailable-text { color: #91a6b2; font-size: .75rem; }
.ohn-v5-factor-block { margin-top: auto; padding-top: 12px; border-top: 1px solid rgba(155,190,207,.11); }
.ohn-v5-factor-block > span { color: #728b9a; font: 500 .55rem var(--font-mono); letter-spacing: .10em; }
.ohn-v5-factor-list { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; }
.ohn-v5-factor-list span { max-width: 100%; padding: 4px 7px; overflow: hidden; border: 1px solid rgba(155,190,207,.13); border-radius: 7px; color: #a4b8c3; background: rgba(255,255,255,.025); font-size: .62rem; text-overflow: ellipsis; white-space: nowrap; }
.ohn-v5-result-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 14px; padding-top: 10px; border-top: 1px solid rgba(155,190,207,.10); }
.ohn-v5-result-actions a,.ohn-v5-result-actions button { padding: 5px 0; border: 0; color: #7cdece; background: transparent; font-size: .7rem; font-weight: 700; cursor: pointer; }
.ohn-v5-result-actions button { color: #a8b9c4; }
.ohn-v5-interpretation-panel { display: grid; grid-template-columns: 38px minmax(0,1fr) auto; align-items: center; gap: 14px; margin-top: 26px; padding: 17px 19px; border: 1px solid rgba(112,190,219,.16); border-radius: 16px; background: rgba(65,136,166,.055); }
.ohn-v5-interpretation-mark { width: 33px; height: 33px; display: grid; place-items: center; border-radius: 10px; color: #91d6ed; background: rgba(65,153,190,.12); font-weight: 800; }
.ohn-v5-interpretation-panel strong { color: #dcecf1; font-size: .79rem; }
.ohn-v5-interpretation-panel p { margin-top: 4px; color: #9eb3bf; font-size: .72rem; line-height: 1.6; }
.ohn-v5-interpretation-panel > a { color: #85d9d0; font-size: .7rem; font-weight: 650; white-space: nowrap; }
/* Progress: stats and journey */
.ohn-v5-progress-container > .section-head { max-width: 850px; }
.ohn-v5-progress-overview { grid-template-columns: repeat(4,minmax(0,1fr)); }
.ohn-v5-progress-container .roadmap-tools { border: 1px solid rgba(112,224,207,.18); background: linear-gradient(110deg,rgba(13,43,54,.72),rgba(11,29,45,.84)); }
.ohn-v5-progress-container .roadmap-grid { align-items: start; }
.ohn-v5-progress-container .roadmap-card { border-radius: 19px; background: linear-gradient(145deg,rgba(15,35,51,.88),rgba(8,21,34,.9)); transition: border-color .2s ease,transform .2s ease; }
.ohn-v5-progress-container .roadmap-card:hover { border-color: rgba(112,224,207,.3); transform: translateY(-2px); }
.ohn-v5-progress-container .history-list li { display: grid; grid-template-columns: minmax(135px,.55fr) minmax(0,1.5fr) auto; align-items: center; gap: 14px; padding: 14px; border: 1px solid rgba(155,190,207,.10); border-radius: 12px; background: rgba(255,255,255,.018); }
.ohn-v5-progress-container .history-panel { border: 1px solid rgba(155,190,207,.13); border-radius: 18px; background: rgba(10,25,39,.75); }
.ohn-v5-progress-container .trend-card { border-radius: 14px; background: linear-gradient(150deg,rgba(17,38,54,.84),rgba(8,22,34,.88)); }
/* Preparation: consultation workspace */
.ohn-v5-prep-heading { align-items: center; }
.ohn-v5-prep-heading h1 { max-width: 760px; }
.ohn-v5-prep-workspace { display: grid; grid-template-columns: 238px minmax(0,1fr); align-items: start; gap: 21px; }
.ohn-v5-prep-rail { position: sticky; top: 106px; display: grid; gap: 12px; }
.ohn-v5-prep-rail-card,.ohn-v5-prep-index,.ohn-v5-prep-rail-note { padding: 17px; border: 1px solid rgba(155,190,207,.14); border-radius: 16px; background: linear-gradient(145deg,rgba(15,35,52,.88),rgba(8,21,34,.9)); }
.ohn-v5-prep-rail-card { position: relative; display: grid; gap: 9px; }
.ohn-v5-prep-rail-card > strong { max-width: 170px; color: #e7f3f5; font-size: .95rem; }
.ohn-v5-prep-rail-card > p { color: #8fa7b4; font-size: .7rem; line-height: 1.5; }
.ohn-v5-status-dot { position: absolute; top: 20px; right: 18px; }
.ohn-v5-status-dot.is-fallback { background: #c6a76c; box-shadow: 0 0 0 4px rgba(198,167,108,.10); }
.ohn-v5-brief-meta { display: flex; justify-content: space-between; gap: 8px; padding-top: 8px; border-top: 1px solid rgba(155,190,207,.11); }
.ohn-v5-brief-meta span { color: #7892a1; font-size: .64rem; }
.ohn-v5-brief-meta strong { max-width: 120px; overflow: hidden; color: #bdcdd5; font-size: .65rem; text-align: right; text-overflow: ellipsis; white-space: nowrap; }
.ohn-v5-prep-index { display: grid; gap: 4px; }
.ohn-v5-prep-index a { padding: 9px 10px; border-radius: 9px; color: #9eb2be; font-size: .73rem; transition: color .18s ease,background .18s ease; }
.ohn-v5-prep-index a:hover { color: #e8faf5; background: rgba(73,217,195,.08); }
.ohn-v5-prep-rail-note { border-color: rgba(112,190,219,.14); background: rgba(56,133,164,.055); }
.ohn-v5-prep-rail-note strong { color: #b8d9e3; font-size: .75rem; }
.ohn-v5-prep-rail-note p { margin-top: 6px; color: #91aab6; font-size: .69rem; line-height: 1.6; }
.ohn-v5-prep-main { min-width: 0; }
.ohn-v5-prep-report { overflow: hidden; padding: clamp(19px,2.4vw,30px); border-radius: 22px; }
.ohn-v5-report-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 17px; }
.ohn-v5-report-header h2 { margin: 7px 0 4px; color: #edf6f7; font-size: 1.55rem; }
.ohn-v5-report-header p { color: #95aeba; font-size: .78rem; }
.ohn-v5-ai-badge,.ohn-v5-fallback-badge { display: inline-flex; align-items: center; gap: 8px; padding: 7px 10px; border: 1px solid rgba(112,224,207,.20); border-radius: 999px; color: #8be3d3; background: rgba(73,217,195,.06); font-size: .65rem; white-space: nowrap; }
.ohn-v5-fallback-badge { color: #b7c4c9; border-color: rgba(155,190,207,.16); background: rgba(255,255,255,.03); }
.ohn-v5-report-disclaimer { margin: 17px 0 8px; padding: 12px 14px; border: 1px solid rgba(112,190,219,.15); border-radius: 12px; color: #aac5d0; background: rgba(56,133,164,.055); font-size: .73rem; line-height: 1.65; }
.ohn-v5-report-status { margin: 8px 0 15px; color: #8bb9b4; font-size: .69rem; }
.ohn-v5-overview-copy { padding: 14px 0 4px; }
.ohn-v5-overview-copy p { margin-top: 7px; color: #c1d0d7; font-size: .88rem; line-height: 1.78; }
.ohn-v5-measurements { margin-top: 16px; border: 1px solid rgba(155,190,207,.13); border-radius: 14px; background: rgba(255,255,255,.018); }
.ohn-v5-measurements summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 13px 15px; cursor: pointer; list-style: none; }
.ohn-v5-measurements summary::-webkit-details-marker { display: none; }
.ohn-v5-measurements summary strong,.ohn-v5-measurements summary small { display: block; }
.ohn-v5-measurements summary strong { color: #dce9ed; font-size: .77rem; }
.ohn-v5-measurements summary small { margin-top: 3px; color: #8099a8; font-size: .65rem; }
.ohn-v5-summary-chevron { color: #80dccc; font-size: 1.1rem; transition: transform .2s ease; }
.ohn-v5-measurements[open] .ohn-v5-summary-chevron { transform: rotate(180deg); }
.ohn-v5-measurement-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 8px; padding: 0 13px 13px; }
.ohn-v5-measurement-grid > div { padding: 10px; border: 1px solid rgba(155,190,207,.10); border-radius: 10px; background: rgba(4,14,23,.35); }
.ohn-v5-measurement-grid span,.ohn-v5-measurement-grid strong { display: block; }
.ohn-v5-measurement-grid span { color: #8199a6; font-size: .63rem; }
.ohn-v5-measurement-grid strong { margin-top: 4px; color: #dce9ed; font-size: .77rem; font-variant-numeric: tabular-nums; }
.ohn-v5-prep-section { margin-top: 34px; scroll-margin-top: 110px; }
.ohn-v5-screening-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 11px; }
.ohn-v5-screening-card { min-width: 0; padding: 16px; border: 1px solid rgba(155,190,207,.13); border-radius: 15px; background: linear-gradient(145deg,rgba(15,34,50,.83),rgba(8,22,35,.87)); transition: border-color .2s ease,transform .2s ease; }
.ohn-v5-screening-card:hover { transform: translateY(-2px); border-color: rgba(112,224,207,.26); }
.ohn-v5-screening-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.ohn-v5-screening-card-head h3 { color: #e6f0f3; font-size: .83rem; font-weight: 700; }
.ohn-v5-screening-card-head > span { color: #83e0d0; font: 700 1.08rem var(--font-display); white-space: nowrap; }
.ohn-v5-score-track { height: 5px; overflow: hidden; margin: 10px 0 7px; border-radius: 999px; background: rgba(155,190,207,.12); }
.ohn-v5-score-track > span { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg,#4ccab7,#82ccef,#afa0e9); box-shadow: 0 0 12px rgba(112,224,207,.23); }
.ohn-v5-screening-band { color: #8fa9b5; font-size: .63rem; }
.ohn-v5-screening-card > p { margin-top: 9px; color: #aabdc7; font-size: .73rem; line-height: 1.65; }
.ohn-v5-signal-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 10px; }
.ohn-v5-signal-chips span { max-width: 100%; padding: 4px 6px; overflow: hidden; border: 1px solid rgba(155,190,207,.12); border-radius: 7px; color: #95aeb9; background: rgba(255,255,255,.022); font-size: .58rem; text-overflow: ellipsis; }
.ohn-v5-card-link,.ohn-v5-inline-link { display: inline-flex; gap: 6px; margin-top: 11px; color: #7ddfce; font-size: .68rem; font-weight: 700; }
.ohn-v5-attribution-caveat { margin-top: 11px; color: #8198a5; font-size: .67rem; line-height: 1.6; }
.ohn-v5-guidance-grid { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 11px; }
.ohn-v5-guidance-card { min-width: 0; display: flex; flex-direction: column; padding: 17px; border: 1px solid rgba(155,190,207,.14); border-radius: 16px; background: linear-gradient(145deg,rgba(16,37,53,.85),rgba(8,22,35,.88)); }
.ohn-v5-guidance-icon { width: 31px; height: 31px; display: grid; place-items: center; margin-bottom: 15px; border: 1px solid rgba(112,224,207,.18); border-radius: 10px; color: #7fe0d0; background: rgba(73,217,195,.07); font: 500 .64rem var(--font-mono); }
.ohn-v5-guidance-card h3 { margin: 0 0 12px; color: #e3eef1; font-size: .87rem; }
.ohn-v5-guidance-card ul { margin: 0; padding-left: 16px; display: grid; gap: 9px; }
.ohn-v5-guidance-card li { color: #adbec7; font-size: .72rem; line-height: 1.65; }
.ohn-v5-muted { margin-top: 8px; color: #8299a6; font-size: .69rem; }
.ohn-v5-missing-panel { display: grid; grid-template-columns: minmax(190px,.7fr) minmax(0,1.3fr); gap: 16px; align-items: center; margin-top: 13px; padding: 16px; border: 1px solid rgba(226,183,104,.18); border-radius: 15px; background: rgba(226,183,104,.045); }
.ohn-v5-missing-panel h3 { margin: 5px 0 4px; color: #ead3a6; font-size: .88rem; }
.ohn-v5-missing-panel p { color: #b7a98b; font-size: .67rem; line-height: 1.6; }
.ohn-v5-missing-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.ohn-v5-missing-tags span { padding: 5px 8px; border: 1px solid rgba(226,183,104,.17); border-radius: 8px; color: #dfc68e; background: rgba(226,183,104,.04); font-size: .62rem; }
.ohn-v5-roadmap-summary-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 9px; }
.ohn-v5-roadmap-summary { padding: 13px; border: 1px solid rgba(155,190,207,.12); border-radius: 12px; background: rgba(11,26,40,.72); }
.ohn-v5-roadmap-summary > div { display: flex; justify-content: space-between; gap: 10px; }
.ohn-v5-roadmap-summary strong { color: #dce8ed; font-size: .72rem; }
.ohn-v5-roadmap-summary span { color: #81dfcf; font: 600 .69rem var(--font-mono); }
.ohn-v5-roadmap-summary .ohn-v5-score-track { margin: 9px 0 6px; }
.ohn-v5-roadmap-summary small { color: #879eaa; font-size: .63rem; }
.ohn-v5-evidence-empty { display: flex; align-items: center; gap: 14px; padding: 23px; border: 1px dashed rgba(155,190,207,.20); border-radius: 16px; background: rgba(255,255,255,.015); }
.ohn-v5-evidence-icon { width: 38px; height: 38px; flex: 0 0 auto; display: grid; place-items: center; border-radius: 12px; color: #94c8d3; background: rgba(79,154,176,.10); font-size: 1.3rem; }
.ohn-v5-evidence-empty strong { color: #dce9ed; font-size: .78rem; }
.ohn-v5-evidence-empty p { margin-top: 5px; color: #92a8b4; font-size: .7rem; line-height: 1.6; }
.ohn-v5-evidence-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; }
.ohn-v5-evidence-card { min-width: 0; padding: 17px; border: 1px solid rgba(155,190,207,.14); border-radius: 16px; background: rgba(10,26,40,.79); }
.ohn-v5-evidence-meta { display: flex; justify-content: space-between; gap: 10px; color: #8299a7; font-size: .63rem; }
.ohn-v5-evidence-category { display: inline-block; margin-top: 12px; color: #7edfd0; font: 500 .59rem var(--font-mono); text-transform: uppercase; }
.ohn-v5-evidence-card h3 { margin: 6px 0; color: #e4eff3; font-size: .9rem; }
.ohn-v5-evidence-card > p { color: #a9bdc7; font-size: .72rem; line-height: 1.65; }
.ohn-v5-evidence-review { margin-top: 11px; padding: 9px; border: 1px solid rgba(226,183,104,.15); border-radius: 9px; color: #ddc690; background: rgba(226,183,104,.04); font-size: .64rem; line-height: 1.55; }
.ohn-v5-source { margin-top: 10px; padding: 11px; border-radius: 10px; background: rgba(255,255,255,.025); }
.ohn-v5-source strong,.ohn-v5-source small { display: block; }
.ohn-v5-source strong { color: #d5e5ea; font-size: .72rem; }
.ohn-v5-source small { margin: 4px 0; color: #839aa7; font-size: .61rem; line-height: 1.5; }
.ohn-v5-source p { color: #a7bbc5; font-size: .68rem; line-height: 1.6; }
.ohn-v5-source a { display: inline-block; margin-top: 7px; color: #7de0d0; font-size: .67rem; }
.ohn-v5-generating-state { display: flex; align-items: center; gap: 22px; width: min(100%,850px); margin: 38px auto; padding: 28px; border: 1px solid rgba(112,224,207,.18); border-radius: 20px; background: rgba(12,29,44,.86); }
.ohn-v5-generating-state h2 { margin: 7px 0; color: #e9f4f6; font-size: 1.3rem; }
.ohn-v5-generating-state p { max-width: 630px; color: #9cb2be; font-size: .83rem; line-height: 1.7; }
.ohn-v5-loading-track { height: 4px; overflow: hidden; margin-top: 16px; border-radius: 999px; background: rgba(155,190,207,.12); }
.ohn-v5-loading-track span { display: block; width: 34%; height: 100%; border-radius: inherit; background: linear-gradient(90deg,#54cfbd,#8bc9ed,#a99be9); animation: ohn-v5-loading-slide 1.8s ease-in-out infinite; }
@keyframes ohn-v5-loading-slide { 0% { transform: translateX(-110%); } 100% { transform: translateX(330%); } }
/* How it works */
.ohn-v5-how-heading { align-items: center; }
.ohn-v5-how-timeline { position: relative; display: grid; gap: 13px; max-width: 1160px; margin: 25px auto 0; }
.ohn-v5-how-timeline::before { content: ""; position: absolute; top: 35px; bottom: 35px; left: 26px; width: 1px; background: linear-gradient(180deg,rgba(112,224,207,.52),rgba(112,190,219,.19),transparent); }
.ohn-v5-how-step { position: relative; display: grid; grid-template-columns: 54px minmax(0,1fr) minmax(210px,.55fr); align-items: center; gap: 20px; padding: 22px; border: 1px solid rgba(155,190,207,.13); border-radius: 18px; background: linear-gradient(145deg,rgba(14,33,49,.82),rgba(8,21,34,.86)); }
.ohn-v5-how-marker { z-index: 1; width: 52px; height: 52px; display: grid; place-items: center; border: 1px solid rgba(112,224,207,.3); border-radius: 16px; color: #8de5d6; background: #0d2935; box-shadow: 0 0 26px rgba(73,217,195,.12); font: 600 .76rem var(--font-mono); }
.ohn-v5-how-content h2 { margin: 6px 0; color: #e9f2f5; font-size: 1.12rem; }
.ohn-v5-how-content p { max-width: 690px; color: #9db2be; font-size: .79rem; line-height: 1.7; }
.ohn-v5-how-content a { display: inline-block; margin-top: 11px; color: #7fe0d0; font-size: .72rem; font-weight: 650; }
.ohn-v5-how-aside { display: flex; flex-direction: column; gap: 5px; padding: 14px; border-left: 1px solid rgba(155,190,207,.12); }
.ohn-v5-how-aside strong { color: #cfdee4; font-size: .76rem; }
.ohn-v5-how-aside span { color: #849eaa; font-size: .67rem; line-height: 1.5; }
.ohn-v5-how-safety { display: flex; align-items: flex-start; gap: 13px; margin-top: 25px; padding: 17px; border: 1px solid rgba(226,183,104,.17); border-radius: 15px; background: rgba(226,183,104,.04); }
.ohn-v5-how-safety-icon { width: 30px; height: 30px; flex: 0 0 auto; display: grid; place-items: center; border-radius: 10px; color: #e5c98f; background: rgba(226,183,104,.10); font-weight: 800; }
.ohn-v5-how-safety strong { color: #e8d2a5; font-size: .78rem; }
.ohn-v5-how-safety p { margin-top: 4px; color: #b6a98e; font-size: .7rem; line-height: 1.6; }
/* Profile, settings and authentication get distinct page-specific hierarchy */
#app .profile-wrap,#app .settings-wrap { width: min(100%,1260px); }
#app .profile-grid { grid-template-columns: minmax(230px,.64fr) minmax(0,1.55fr); gap: 18px; }
#app .account-side { position: sticky; top: 105px; border-radius: 19px; background: linear-gradient(150deg,rgba(15,36,52,.9),rgba(8,22,35,.9)); }
#app .profile-form,#app .settings-card { border-radius: 19px; background: linear-gradient(150deg,rgba(15,36,52,.87),rgba(8,22,35,.9)); }
#app .settings-grid { grid-template-columns: minmax(0,1.15fr) minmax(300px,.85fr); align-items: start; }
#app .security-card { position: sticky; top: 105px; }
#app .account-wrap { width: min(100%,1160px); }
#app .account-intro { position: relative; padding: 28px 0 28px 27px; border-left: 2px solid rgba(112,224,207,.4); }
#app .account-intro::before { content: ""; position: absolute; top: 25px; left: -5px; width: 8px; height: 8px; border-radius: 50%; background: #75e1d0; box-shadow: 0 0 16px rgba(112,224,207,.65); }
#app .account-card { border-radius: 23px; box-shadow: 0 28px 80px -48px rgba(0,0,0,.88),0 1px 0 rgba(255,255,255,.04) inset; }
/* Navigation and global motion polish */
#app .nav-wrap { transition: transform .25s ease,top .25s ease; }
#app .nav-item { position: relative; }
#app .nav-item::after { content: ""; position: absolute; right: 14px; bottom: 4px; left: 14px; height: 2px; border-radius: 99px; background: linear-gradient(90deg,#68ddca,#81c9ee); transform: scaleX(0); transform-origin: left; transition: transform .22s ease; }
#app .nav-item.active::after { transform: scaleX(1); }
#app .glass-panel--hover { transition: transform .25s cubic-bezier(.2,.8,.2,1),border-color .25s ease,box-shadow .25s ease; }
#app .footer { position: relative; z-index: 1; }
.ohn-v5-page .section-head,.ohn-v5-page .ohn-v5-page-heading,.ohn-v5-page .ohn-v5-metric-card,.ohn-v5-page .ohn-v5-section-heading-row { animation: ohn-v5-rise-in .55s both; }
.ohn-v5-page .ohn-v5-metric-card:nth-child(2) { animation-delay: .06s; }
.ohn-v5-page .ohn-v5-metric-card:nth-child(3) { animation-delay: .12s; }
.ohn-v5-page .ohn-v5-metric-card:nth-child(4) { animation-delay: .18s; }
@keyframes ohn-v5-rise-in { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
/* Disease detail: explain the estimate with a clear two-sided attribution layout */
#app .detail-inner { max-width: 1260px; }
#app .detail-header { padding: 22px 0 27px; border-bottom: 1px solid rgba(155,190,207,.13); }
#app .detail-header > div:first-child { max-width: 820px; }
#app .detail-header h1 { font-size: clamp(2.2rem,4vw,3.4rem); letter-spacing: -.04em; }
#app .explanation-method { padding: 17px 20px; border-color: rgba(112,190,219,.17); background: rgba(56,133,164,.055); }
#app .detail-grid { align-items: stretch; gap: 15px; margin-top: 21px; }
#app .detail-grid .panel { height: 100%; padding: 21px; border-radius: 18px; background: linear-gradient(145deg,rgba(15,35,51,.86),rgba(8,21,34,.89)); }
#app .attribution-row { min-height: 60px; }
#app .guidance-panel { padding: 23px; border-radius: 19px; background: linear-gradient(145deg,rgba(14,33,49,.88),rgba(8,21,34,.91)); }
#app .guidance-item { padding: 18px 0; }
/* Profile/settings: make account identity and forms clearly distinct */
#app .profile-page .page-head,#app .settings-page .page-head { max-width: 780px; margin-bottom: 26px; }
#app .profile-page .profile-grid { grid-template-columns: minmax(230px,.62fr) minmax(0,1.5fr); align-items: start; gap: 18px; }
#app .profile-page .account-side { position: sticky; top: 108px; min-height: 235px; border-radius: 20px; background: radial-gradient(circle at 12% 0,rgba(74,206,188,.12),transparent 58%),linear-gradient(145deg,rgba(15,35,52,.91),rgba(8,21,34,.93)); }
#app .profile-page .avatar { width: 68px; height: 68px; border: 1px solid rgba(112,224,207,.25); border-radius: 21px; box-shadow: 0 10px 34px -20px rgba(112,224,207,.8); }
#app .profile-page .profile-form,#app .settings-page .settings-card { border-radius: 20px; background: linear-gradient(145deg,rgba(15,35,52,.90),rgba(8,21,34,.93)); }
#app .profile-page .form-grid { gap: 14px; }
#app .profile-page .field input,#app .profile-page .field select { min-height: 45px; }
#app .settings-page .settings-grid { grid-template-columns: minmax(0,1.15fr) minmax(290px,.85fr); align-items: start; gap: 16px; }
#app .settings-page .settings-card { padding: clamp(19px,2.3vw,29px); }
#app .settings-page .security-card { position: sticky; top: 108px; }
#app .settings-page .field-row,#app .settings-page .toggle-row { padding: 14px 0; }
#app .settings-page .privacy-note { padding: 14px 16px; border: 1px solid rgba(226,183,104,.14); border-radius: 13px; background: rgba(226,183,104,.035); }
/* Authentication: calmer single-purpose layout */
#app .account-wrap { display: grid; grid-template-columns: minmax(0,.9fr) minmax(380px,1.1fr); align-items: center; gap: clamp(28px,6vw,78px); width: min(100%,1120px); }
#app .account-intro { max-width: 500px; }
#app .account-intro h1 { font-size: clamp(2.2rem,4.5vw,3.5rem); line-height: 1.04; }
#app .account-card { width: 100%; max-width: 560px; justify-self: end; padding: clamp(22px,3vw,36px); }
#app .account-card .field { margin-bottom: 15px; }
#app .account-card .submit-btn { width: 100%; min-height: 49px; }
#app .account-page .fine-print { max-width: 470px; line-height: 1.65; }
/* Refined hover/focus states and motion: meaning over ornament */
#app .ohn-v5-result-card:focus-within,#app .ohn-v5-guidance-card:focus-within,#app .ohn-v5-evidence-card:focus-within { outline: 1px solid rgba(112,224,207,.44); outline-offset: 2px; }
#app .ohn-v5-roadmap-summary,#app .ohn-v5-screening-card,#app .ohn-v5-evidence-card { box-shadow: 0 1px 0 rgba(255,255,255,.025) inset; }
#app .ohn-v5-rail-card,#app .ohn-v5-how-step,#app .ohn-v5-guidance-card { transition: transform .22s ease,border-color .22s ease,box-shadow .22s ease; }
#app .ohn-v5-rail-card:hover,#app .ohn-v5-how-step:hover,#app .ohn-v5-guidance-card:hover { transform: translateY(-2px); border-color: rgba(112,224,207,.24); box-shadow: 0 16px 38px -30px rgba(73,217,195,.26); }
#app .ohn-v5-metric-card { transition: transform .22s ease,border-color .22s ease; }
#app .ohn-v5-metric-card:hover { transform: translateY(-2px); border-color: rgba(112,224,207,.27); }
#app .ohn-v5-result-card, #app .ohn-v5-screening-card, #app .ohn-v5-evidence-card { will-change: transform; }
#app .ohn-v5-result-card:hover .ohn-v5-result-kicker { color: #8bded3; }
#app .ohn-v5-score-track > span { animation: ohn-v5-score-reveal .8s cubic-bezier(.2,.8,.2,1) both; transform-origin: left; }
@keyframes ohn-v5-score-reveal { from { transform: scaleX(.25); opacity: .5; } to { transform: scaleX(1); opacity: 1; } }
#app button:focus-visible,#app a:focus-visible,#app summary:focus-visible { outline: 2px solid #7fe1d1; outline-offset: 3px; }
@media(max-width:900px) { #app .account-wrap { grid-template-columns: 1fr; gap: 22px; } #app .account-card { justify-self: stretch; max-width: 680px; } #app .settings-page .security-card { position: static; } #app .profile-page .account-side { position: static; } }
@media(max-width:720px) { #app .profile-page .profile-grid,#app .settings-page .settings-grid { grid-template-columns: 1fr; } #app .detail-header { align-items: flex-start; } #app .detail-grid { grid-template-columns: 1fr; } }
/* Print: make the preparation brief useful on paper/PDF */
@media print {
  body { color: #17212a !important; background: #fff !important; }
  .ohn-v5-ambient-background,.nav-wrap,.footer,.ohn-v5-prep-rail,.ohn-v5-heading-actions,.demo-banner { display: none !important; }
  .app-shell main { padding-top: 0 !important; }
  .ohn-v5-preparation-page,.ohn-v5-prep-report,.ohn-v5-screening-card,.ohn-v5-guidance-card,.ohn-v5-evidence-card { color: #17212a !important; background: #fff !important; box-shadow: none !important; border-color: #d6e0e5 !important; }
  .ohn-v5-prep-workspace { display: block !important; }
  .ohn-v5-prep-report,.ohn-v5-prep-section { break-inside: avoid; }
  .ohn-v5-screening-grid,.ohn-v5-guidance-grid,.ohn-v5-evidence-grid { grid-template-columns: repeat(2,minmax(0,1fr)) !important; }
  .ohn-v5-screening-card h3,.ohn-v5-guidance-card h3,.ohn-v5-evidence-card h3,.ohn-v5-report-header h2 { color: #17212a !important; }
  .ohn-v5-screening-card p,.ohn-v5-guidance-card li,.ohn-v5-evidence-card p,.ohn-v5-overview-copy p { color: #354955 !important; }
  a { color: #125e66 !important; text-decoration: none !important; }
}
@media(max-width:1120px) {
  .ohn-v5-results-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .ohn-v5-prep-workspace { grid-template-columns: 205px minmax(0,1fr); gap: 15px; }
  .ohn-v5-progress-overview { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .ohn-v5-guidance-grid { grid-template-columns: 1fr 1fr; }
  .ohn-v5-guidance-card:last-child { grid-column: 1 / -1; }
}
@media(max-width:900px) {
  .ohn-v5-assessment-layout { grid-template-columns: 1fr; }
  .ohn-v5-assessment-rail { position: static; grid-template-columns: repeat(2,minmax(0,1fr)); }
  .ohn-v5-assessment-progress-card { grid-row: span 2; }
  .ohn-v5-prep-workspace { grid-template-columns: 1fr; }
  .ohn-v5-prep-rail { position: static; grid-template-columns: 1fr 1fr; }
  .ohn-v5-prep-index { grid-column: 1 / -1; grid-template-columns: repeat(3,minmax(0,1fr)); align-items: center; }
  .ohn-v5-prep-index .eyebrow { grid-column: 1 / -1; }
  .ohn-v5-prep-rail-note { display: none; }
  .ohn-v5-how-step { grid-template-columns: 54px minmax(0,1fr); }
  .ohn-v5-how-aside { grid-column: 2; padding: 8px 0 0; border-left: 0; border-top: 1px solid rgba(155,190,207,.12); }
}
@media(max-width:700px) {
  html { scroll-padding-top: 90px; }
  .ohn-v5-page-heading { align-items: flex-start; flex-direction: column; gap: 17px; }
  .ohn-v5-page-heading h1 { font-size: clamp(2.1rem,8vw,3rem); }
  .ohn-v5-results-metrics { grid-template-columns: 1fr 1fr; }
  .ohn-v5-results-metrics .ohn-v5-metric-card:last-child { grid-column: 1 / -1; }
  .ohn-v5-interpretation-panel { grid-template-columns: 34px minmax(0,1fr); }
  .ohn-v5-interpretation-panel > a { grid-column: 2; }
  .ohn-v5-prep-rail { grid-template-columns: 1fr; }
  .ohn-v5-prep-index { grid-template-columns: 1fr 1fr; }
  .ohn-v5-measurement-grid { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .ohn-v5-guidance-grid,.ohn-v5-screening-grid,.ohn-v5-evidence-grid { grid-template-columns: 1fr; }
  .ohn-v5-guidance-card:last-child { grid-column: auto; }
  .ohn-v5-missing-panel { grid-template-columns: 1fr; }
  .ohn-v5-progress-container .history-list li { grid-template-columns: 1fr; }
  .ohn-v5-how-step { grid-template-columns: 42px minmax(0,1fr); gap: 13px; padding: 15px; }
  .ohn-v5-how-marker { width: 42px; height: 42px; border-radius: 13px; }
  .ohn-v5-generating-state { align-items: flex-start; flex-direction: column; padding: 21px; }
}
@media(max-width:560px) {
  .ohn-v5-metric-grid,.ohn-v5-progress-overview,.ohn-v5-results-grid { grid-template-columns: 1fr; }
  .ohn-v5-results-metrics .ohn-v5-metric-card:last-child { grid-column: auto; }
  .ohn-v5-results-heading .ohn-v5-heading-actions,.ohn-v5-heading-actions { width: 100%; }
  .ohn-v5-heading-actions .btn { flex: 1; width: auto; }
  .ohn-v5-assessment-rail { grid-template-columns: 1fr; }
  .ohn-v5-assessment-progress-card { grid-row: auto; }
  .ohn-v5-assessment-main .field-grid { grid-template-columns: 1fr; }
  .ohn-v5-filter-bar { overflow-x: auto; flex-wrap: nowrap; }
  .ohn-v5-filter-bar button { flex: 0 0 auto; }
  .ohn-v5-how-heading .btn { width: 100%; }
}
@media(prefers-reduced-motion:reduce) {
  .ohn-v5-ambient-background video { display: none !important; }
  .ohn-v5-ambient-glow,.ohn-v5-signal-trace,.ohn-v5-loading-orbit,.ohn-v5-loading-track span { animation: none !important; }
  .ohn-v5-page *, .ohn-v5-page *::before, .ohn-v5-page *::after { animation-duration: .001ms !important; animation-iteration-count: 1 !important; transition-duration: .001ms !important; }
}
'@
    Write-Text $CssPath $ExperienceCss

    # Import V5 CSS after V4/main CSS so the experience layer wins intentionally.
    $MainJsPath = Join-Path $Frontend 'src\main.js'
    $MainJs = Read-Text $MainJsPath
    if (-not $MainJs.Contains('onehealthnet-experience-v5.css')) {
        if ($MainJs.Contains('onehealthnet-product-ui-v4.css')) {
            $MainJs = $MainJs.Replace('import "./assets/styles/onehealthnet-product-ui-v4.css";', 'import "./assets/styles/onehealthnet-product-ui-v4.css";' + "`r`n" + 'import "./assets/styles/onehealthnet-experience-v5.css";')
        } else {
            $MainJs = $MainJs.Replace('import "./assets/styles/main.css";', 'import "./assets/styles/main.css";' + "`r`n" + 'import "./assets/styles/onehealthnet-experience-v5.css";')
        }
        Write-Text $MainJsPath $MainJs
    }

    # -------------------------------------------------------------------------
    # 11. STATIC SOURCE CHECKS + PRODUCTION BUILD
    # -------------------------------------------------------------------------
    $Checks = @(
        @{ Path = 'src\App.vue'; Text = 'ohn-v5-ambient-background'; Name = 'Fixed background layer' },
        @{ Path = 'src\views\AssessmentPage.vue'; Text = 'ohn-v5-assessment-layout'; Name = 'Assessment workspace' },
        @{ Path = 'src\views\ResultsPage.vue'; Text = 'filteredResults'; Name = 'Results filters' },
        @{ Path = 'src\views\ProgressPage.vue'; Text = 'ohn-v5-progress-overview'; Name = 'Progress overview' },
        @{ Path = 'src\views\RecommendationsPage.vue'; Text = 'ohn-v5-prep-workspace'; Name = 'Preparation workspace' },
        @{ Path = 'src\views\RecommendationsPage.vue'; Text = 'Interpret this estimate alongside available health history'; Name = 'Quote-safe preparation template expression' },
        @{ Path = 'src\views\HowItWorksPage.vue'; Text = 'ohn-v5-how-timeline'; Name = 'Patient journey timeline' },
        @{ Path = 'src\main.js'; Text = 'onehealthnet-experience-v5.css'; Name = 'V5 design layer import' },
        @{ Path = 'index.html'; Text = 'family=Bricolage+Grotesque'; Name = 'Display font' },
        @{ Path = 'index.html'; Text = 'family=IBM+Plex+Sans'; Name = 'Original body font restored' }
    )
    foreach ($check in $Checks) {
        $source = Read-Text (Join-Path $Frontend $check.Path)
        if (-not $source.Contains($check.Text)) { throw "Source verification failed: $($check.Name)" }
        Write-Host ("PASS: " + $check.Name) -ForegroundColor Green
    }

    Set-Location $Frontend
    Write-Host "`nRunning production build..." -ForegroundColor Cyan
    $BuildStamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $BuildStdOut = Join-Path $env:TEMP ("OneHealthNet_V5_Build_" + $BuildStamp + ".stdout.txt")
    $BuildStdErr = Join-Path $env:TEMP ("OneHealthNet_V5_Build_" + $BuildStamp + ".stderr.txt")
    $BuildProcess = Start-Process -FilePath $env:ComSpec -ArgumentList @('/d', '/s', '/c', 'npm run build') `
        -WorkingDirectory $Frontend -RedirectStandardOutput $BuildStdOut `
        -RedirectStandardError $BuildStdErr -Wait -PassThru -NoNewWindow
    if (Test-Path $BuildStdOut) { Get-Content $BuildStdOut }
    if (Test-Path $BuildStdErr) {
        $BuildWarnings = Get-Content $BuildStdErr
        if ($BuildWarnings) { Write-Warning ($BuildWarnings -join [Environment]::NewLine) }
    }
    if ($BuildProcess.ExitCode -ne 0) { throw "Production build failed with exit code $($BuildProcess.ExitCode)." }

    Write-Host "`nONEHEALTHNET EXPERIENCE UPGRADE V5: COMPLETE" -ForegroundColor Green
    Write-Host "Backup directory: $BackupDirectory"
    Write-Host "Updated UX: fixed Aurora layer, typography, Assessment workspace, Results filters, Progress overview, Preparation workspace/print, How-it-works timeline."
    Write-Host "No backend, database, model, RAG, API or route definitions were changed."
}
catch {
    Write-Warning ("Installer error: " + $_.Exception.Message)
    Write-Warning "The installer encountered an error. Restoring backed-up files..."
    foreach ($relative in $FilesToBackup) {
        $backup = Join-Path $BackupDirectory $relative
        $target = Join-Path $Frontend $relative
        if (Test-Path -LiteralPath $backup) { Copy-Item -LiteralPath $backup -Destination $target -Force }
    }
    $newCss = Join-Path $Frontend 'src\assets\styles\onehealthnet-experience-v5.css'
    if (Test-Path -LiteralPath $newCss) { Remove-Item -LiteralPath $newCss -Force }
    Write-Warning "Rollback completed from: $BackupDirectory"
    throw
}
