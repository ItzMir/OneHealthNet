<template>
  <section class="recs section">
    <div class="container">
      <header class="section-head">
        <span class="eyebrow">Appointment preparation</span>
        <h1>Prepare for a more useful <span class="gradient-text-animated">health conversation</span></h1>
        <p class="section-sub">This page helps organise information and questions for a healthcare professional. The local language model can personalise educational preparation, but it does not diagnose, select tests, prescribe, or make clinical decisions.</p>
      </header>

      <div v-if="loading" class="empty-state glass-panel">Loading your saved assessment context…</div>
      <p v-else-if="error" class="error-note" role="alert">{{ error }}</p>
      <div v-else-if="!history.length" class="empty-state glass-panel">
        <h2>No saved assessment is available</h2>
        <p>Complete an assessment first. You can still maintain independent roadmaps in the Progress page.</p>
        <router-link to="/assessment" class="btn btn-primary">Complete an assessment</router-link>
      </div>

      <template v-else>
        <section v-if="guideLoading" class="empty-state glass-panel" aria-live="polite">Preparing your appointment guide…</section>
        <section v-else-if="guide" class="prep-guide glass-panel" aria-labelledby="prep-guide-title">
          <div class="guide-heading">
            <div><span class="eyebrow">Based on your latest saved assessment</span><h2 id="prep-guide-title">Your preparation brief</h2></div>
            <span v-if="guide.ai_generated" class="ai-label">Local AI · educational draft</span>
            <span v-else class="fallback-label">Static fallback</span>
          </div>
          <p class="guide-disclaimer">{{ guide.disclaimer || "Educational preparation only. Discuss your circumstances with a qualified healthcare professional." }}</p>
          <p v-if="guide.message" class="guide-status">{{ guide.message }}</p>
          <section v-if="guide.overall_overview || guide.screening_estimates?.length" class="screening-overview">
            <h3>What your screening profile shows</h3>
            <p v-if="guide.overall_overview">{{ guide.overall_overview }}</p>
            <details v-if="guide.recorded_measurements?.length" class="recorded-measurements">
              <summary>Measurements recorded in this assessment ({{ guide.recorded_measurements.length }})</summary>
              <div class="recorded-measurement-grid">
                <div v-for="measurement in guide.recorded_measurements" :key="measurement.field">
                  <span>{{ measurement.label }}</span>
                  <strong>{{ measurement.value }}{{ measurement.unit ? ` ${measurement.unit}` : "" }}</strong>
                </div>
              </div>
            </details>
            <article v-for="estimate in guide.screening_estimates || []" :key="estimate.disease_key" class="screening-explanation">
              <div class="screening-explanation-head">
                <strong>{{ estimate.disease }}</strong>
                <span>{{ estimate.probability_percent === null ? "Score unavailable" : `${estimate.probability_percent}%` }} · {{ estimate.screening_band }}</span>
              </div>
              <p>{{ explanationFor(estimate.disease_key) || "This estimate is a screening signal and should be interpreted alongside the person's history and clinical assessment." }}</p>
              <div v-if="estimate.model_signals?.length" class="model-signal-list">
                <span v-for="signal in estimate.model_signals" :key="`${estimate.disease_key}-${signal.feature}`">{{ signal.feature }} · {{ signal.direction === "increases_model_estimate" ? "increased model estimate" : "decreased model estimate" }}</span>
              </div>
            </article>
            <p class="attribution-note">Model attribution describes how recorded inputs influenced the model estimate. It does not show causation or establish a test indication.</p>
          </section>
          <div class="guide-grid">
            <section><h3>Preparation tips</h3><ul><li v-for="(item, index) in guide.preparation_tips" :key="`tip-${index}`">{{ item }}</li></ul></section>
            <section><h3>Information to bring</h3><ul><li v-for="(item, index) in guide.bring_to_appointment" :key="`bring-${index}`">{{ item }}</li></ul></section>
            <section><h3>Questions for your clinician</h3><ul><li v-for="(item, index) in guide.questions_for_clinician" :key="`question-${index}`">{{ item }}</li></ul></section>
          </div>
          <section v-if="guide.not_entered?.length" class="missing-info">
            <h3>Information not entered in this assessment</h3>
            <p>These fields were left blank. This list does not mean that you need to obtain them.</p>
            <div class="missing-tags"><span v-for="field in guide.not_entered" :key="field">{{ field }}</span></div>
          </section>
        </section>

        <section v-if="roadmapSummaries.length" class="roadmap-snapshot glass-panel">
          <header class="evidence-heading">
            <div><span class="eyebrow">Your local preparation progress</span><h2>Completed and remaining tasks</h2></div>
            <router-link to="/progress">Open roadmaps →</router-link>
          </header>
          <div class="roadmap-snapshot-grid">
            <article v-for="roadmap in roadmapSummaries" :key="roadmap.diseaseId" class="roadmap-snapshot-card">
              <div class="snapshot-top"><strong>{{ roadmap.title }}</strong><span>{{ roadmap.completionPct }}%</span></div>
              <p>{{ roadmap.completedCount }} completed · {{ roadmap.remainingCount }} remaining</p>
            </article>
          </div>
        </section>

        <section class="evidence-section">
          <header class="evidence-heading"><div><span class="eyebrow">Clinician-approved evidence matches</span><h2>Discussion topics from saved assessments</h2></div><span class="evidence-count">{{ cards.length }} topics</span></header>
          <div v-if="!cards.length" class="empty-state glass-panel"><h3>No evidence-linked topics available</h3><p>{{ emptyMessage }}</p></div>
          <div v-else class="guidance-list">
            <article v-for="card in cards" :key="card.key" class="guidance-card glass-panel">
              <div class="card-meta"><span>{{ card.diseaseName }}</span><span>{{ formatDate(card.date) }}</span></div>
              <span class="category-tag">{{ card.item.category.replaceAll("_", " ") }}</span>
              <h3>{{ card.item.title }}</h3><p>{{ card.item.explanation }}</p>
              <p v-if="card.item.triggering_features?.length" class="trigger">Matched observed model signals: {{ card.item.triggering_features.map((row) => `${row.feature_name} (${row.direction})`).join(", ") }}</p>
              <div class="review-note">This is an evidence-linked discussion topic, not a test order, referral, diagnosis, or treatment instruction. The clinical workflow must review it.</div>
              <div v-for="source in card.item.evidence" :key="source.excerpt_id" class="evidence">
                <strong>{{ source.source_title }}</strong>
                <span>{{ source.issuing_organization }} · {{ source.version }} · {{ source.jurisdiction }} · {{ source.page_reference || "Page not specified" }}</span>
                <p>{{ source.excerpt }}</p>
                <a v-if="source.source_url" :href="source.source_url" target="_blank" rel="noopener noreferrer">Open source document</a>
              </div>
            </article>
          </div>
        </section>
      </template>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { fetchAssessmentHistory, generatePreparationGuide } from "../api/client";
import { NEXT_STEPS } from "../assets/nextSteps";
import { useAuthStore } from "../store/auth";
import { useProgressStore } from "../store/progress";

const auth = useAuthStore();
const progressStore = useProgressStore();
const history = ref([]);
const loading = ref(true);
const guideLoading = ref(false);
const guide = ref(null);
const error = ref("");

const screeningExplanationMap = computed(() => Object.fromEntries(
  (guide.value?.screening_explanations || []).map((row) => [row.disease_key, row.explanation])
));
function explanationFor(diseaseKey) {
  return screeningExplanationMap.value[diseaseKey] || "";
}

function unique(values, limit = 6) {
  return [...new Set(values.map((value) => String(value || "").trim()).filter(Boolean))].slice(0, limit);
}

function staticFallback(assessment) {
  const diseaseIds = (assessment.results || []).map((row) => row.disease).filter((id) => NEXT_STEPS[id]);
  const blocks = diseaseIds.map((id) => NEXT_STEPS[id]);
  const screeningEstimates = (assessment.results || []).map((row) => {
    const probability = Number(row.risk);
    const explanation = row.explanations || {};
    const signals = [
      ...(explanation.top_positive || []).map((item) => ({ feature: item.feature_name, direction: "increases_model_estimate" })),
      ...(explanation.top_negative || []).map((item) => ({ feature: item.feature_name, direction: "decreases_model_estimate" })),
    ].filter((item) => item.feature).slice(0, 6);
    return {
      disease_key: row.disease,
      disease: row.name || row.disease,
      probability_percent: Number.isFinite(probability) && probability >= 0 && probability <= 1
        ? Math.round(probability * 1000) / 10 : null,
      screening_band: row.level || "Unavailable",
      model_signals: signals,
    };
  });
  return {
    status: "static_fallback", ai_generated: false,
    overall_overview: "This brief organises the screening estimates saved with your assessment. These model outputs are not a confirmed health condition.",
    screening_estimates: screeningEstimates,
    screening_explanations: screeningEstimates.map((row) => ({
      disease_key: row.disease_key,
      explanation: `This screening area relates to ${row.disease}. The listed inputs show which recorded features influenced the model estimate; they do not establish a cause.`,
    })),
    preparation_tips: unique(blocks.flatMap((block) => block.preparation || []), 6),
    bring_to_appointment: unique(blocks.flatMap((block) => block.preparation || [])
      .filter((value) => /bring|report|list|record|write down|note/i.test(value)), 5),
    questions_for_clinician: unique(blocks.flatMap((block) => block.questions || []), 6),
    not_entered: [],
    message: "Local Qwen is disabled or unavailable. Showing saved screening information and static preparation prompts instead.",
    disclaimer: "These are general discussion prompts and screening estimates, not medical advice or instructions to obtain a test or treatment.",
  };
}

async function loadPage() {
  progressStore.hydrate(auth.user?.id);
  loading.value = true;
  guideLoading.value = false;
  guide.value = null;
  error.value = "";

  // Resolve the saved-assessment page state independently of the slower LLM call.
  try {
    const data = await fetchAssessmentHistory(20);
    history.value = Array.isArray(data?.items) ? data.items : [];
  } catch (err) {
    error.value = err?.response?.data?.detail || err.message || "Could not load your saved assessment context.";
    history.value = [];
    loading.value = false;
    return;
  }
  loading.value = false;

  const latest = history.value[0];
  if (!latest?.id) return;

  // The LLM has its own visible loading state. A disabled/unavailable model
  // returns a labelled fallback; a failed request is reported separately.
  guideLoading.value = true;
  try {
    const response = await generatePreparationGuide(latest.id);
    if (response && typeof response === "object" && Array.isArray(response.preparation_tips)) {
      guide.value = response;
    } else {
      const fallback = staticFallback(latest);
      fallback.status = "invalid_response";
      fallback.message = "The preparation-guide endpoint returned an unexpected response. Showing general preparation prompts.";
      guide.value = fallback;
    }
  } catch (err) {
    const fallback = staticFallback(latest);
    const detail = err?.response?.data?.detail || err?.message || "Unknown request error";
    fallback.status = "request_error";
    fallback.message = `The personalised guide could not be loaded (${detail}). Showing general preparation prompts.`;
    guide.value = fallback;
  } finally {
    guideLoading.value = false;
  }
}

onMounted(loadPage);

const cards = computed(() => history.value.flatMap((assessment) =>
  (assessment.results || []).flatMap((result) =>
    (result.evidence_guidance?.items || []).map((item) => ({
      key: `${assessment.id}-${result.disease}-${item.code}`,
      diseaseName: result.name, date: assessment.created_at, item,
    })),
  ),
));
const emptyMessage = computed(() => history.value.length
  ? "No clinician-approved rule matched the structured context in your saved assessments, or no approved excerpts are available. Experimental research candidates are not used to fill this gap."
  : "No saved assessment is available yet.");
function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
}
</script>

<style scoped>
.section-head{max-width:800px;margin-bottom:26px}.section-head h1{font-size:clamp(2rem,4vw,2.55rem);margin:10px 0}.section-sub{font-size:.9rem;line-height:1.7;color:var(--text-secondary)}.empty-state{max-width:760px;margin:24px auto;padding:30px;text-align:center}.empty-state h2,.empty-state h3{margin-bottom:8px}.empty-state p{font-size:.84rem;line-height:1.6;color:var(--text-secondary);margin-bottom:12px}.error-note{color:var(--risk-moderate)}
.prep-guide{padding:24px;margin-bottom:32px}.guide-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:14px}.guide-heading h2{font-size:1.3rem;margin-top:6px}.ai-label,.fallback-label{display:inline-flex;align-items:center;border:1px solid var(--border-glass);border-radius:999px;padding:6px 10px;font-size:.68rem;color:var(--teal-soft);white-space:nowrap}.fallback-label{color:var(--text-muted)}.guide-disclaimer{font-size:.8rem;line-height:1.6;color:var(--text-secondary);margin:12px 0}.guide-status{font-size:.76rem;color:var(--text-muted);margin:8px 0 14px}.screening-overview{margin:18px 0;padding:16px;border:1px solid var(--border-glass);border-radius:12px;background:rgba(148,178,220,.035)}.screening-overview>h3{font-size:.95rem;margin:0 0 8px}.screening-overview>p{font-size:.79rem;line-height:1.55;color:var(--text-secondary)}.recorded-measurements{margin:12px 0 6px;padding:10px 0;border-top:1px solid var(--border-glass)}.recorded-measurements summary{cursor:pointer;font-size:.76rem;color:var(--teal-soft)}.recorded-measurement-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin-top:10px}.recorded-measurement-grid>div{display:flex;justify-content:space-between;gap:8px;padding:8px;border-radius:8px;background:rgba(148,178,220,.045)}.recorded-measurement-grid span{font-size:.68rem;color:var(--text-muted)}.recorded-measurement-grid strong{font-size:.7rem;font-variant-numeric:tabular-nums}.screening-explanation{padding:12px 0;border-top:1px solid var(--border-glass)}.screening-explanation-head{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap}.screening-explanation-head strong{font-size:.82rem}.screening-explanation-head span{font-size:.72rem;color:var(--teal-soft);font-variant-numeric:tabular-nums}.screening-explanation>p{font-size:.78rem;line-height:1.55;color:var(--text-secondary);margin:7px 0}.model-signal-list{display:flex;gap:6px;flex-wrap:wrap}.model-signal-list span{font-size:.65rem;border:1px solid var(--border-glass);border-radius:999px;padding:4px 7px;color:var(--text-muted)}.screening-overview .attribution-note{font-size:.68rem;color:var(--text-muted);margin-top:8px}.guide-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.guide-grid section{padding:15px;border:1px solid var(--border-glass);border-radius:12px;background:rgba(148,178,220,.035)}.guide-grid h3,.missing-info h3{font-size:.88rem;margin-bottom:10px}.guide-grid ul{padding-left:18px;display:grid;gap:9px}.guide-grid li{font-size:.8rem;line-height:1.55;color:var(--text-secondary)}.missing-info{margin-top:18px;padding-top:16px;border-top:1px solid var(--border-glass)}.missing-info p{font-size:.76rem;color:var(--text-muted);margin-bottom:9px}.missing-tags{display:flex;flex-wrap:wrap;gap:7px}.missing-tags span{border:1px solid var(--border-glass);border-radius:999px;padding:5px 9px;font-size:.68rem;color:var(--text-muted)}
.evidence-section{margin-top:28px}.evidence-heading{display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:14px}.evidence-heading h2{font-size:1.2rem;margin-top:5px}.evidence-count{font-size:.75rem;color:var(--text-muted)}.guidance-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.guidance-card{padding:22px;min-width:0}.card-meta{display:flex;justify-content:space-between;gap:12px;color:var(--text-muted);font-size:.72rem}.category-tag{display:inline-block;margin-top:12px;color:var(--teal-soft);font-size:.68rem;text-transform:uppercase}.guidance-card h3{font-size:1.02rem;margin:8px 0}.guidance-card p{font-size:.83rem;line-height:1.6}.trigger{margin-top:10px;color:var(--text-muted)}.review-note{margin-top:12px;padding:10px;border:1px solid var(--border-glass);border-radius:9px;color:var(--risk-moderate);font-size:.76rem;line-height:1.5}.evidence{margin-top:12px;padding:12px;border-radius:9px;background:rgba(148,178,220,.06)}.evidence strong,.evidence span{display:block}.evidence strong{font-size:.8rem}.evidence span{font-size:.7rem;color:var(--text-muted);margin:4px 0}.evidence p{font-size:.78rem}.evidence a{display:inline-block;margin-top:8px;color:var(--teal-soft);font-size:.76rem}
@media(max-width:900px){.guide-grid{grid-template-columns:1fr 1fr}.guidance-list{grid-template-columns:1fr}}@media(max-width:620px){.guide-heading,.evidence-heading{align-items:flex-start;flex-direction:column}.guide-grid{grid-template-columns:1fr}.prep-guide{padding:18px}}
</style>
