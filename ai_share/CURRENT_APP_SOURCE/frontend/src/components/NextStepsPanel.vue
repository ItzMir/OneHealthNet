<template>
  <teleport to="body">
    <transition name="fade">
      <div v-if="open" class="panel-backdrop" @click="$emit('close')"></div>
    </transition>
    <transition name="slide">
      <aside v-if="open" class="panel glass-panel" role="dialog" aria-modal="true" aria-label="Appointment preparation">
        <button class="close-btn" @click="$emit('close')" aria-label="Close">×</button>
        <span class="eyebrow">Appointment preparation</span>
        <h2>{{ diseaseName }}</h2>
        <p class="intro">Investigation topics matched to the values in this assessment.</p>

        <section class="panel-section investigation-section">
          <div class="section-heading">
            <h3>Investigation topics</h3>
            <span class="dev-badge">Development preview</span>
          </div>

          <div v-if="previewLoading" class="preview-state">Matching assessment values…</div>
          <div v-else-if="previewError" class="preview-state error" role="alert">
            {{ previewError }}
            <button class="btn btn-ghost retry-btn" @click="loadDevelopmentPreview(true)">Retry</button>
          </div>
          <div v-else-if="!developmentPreview" class="preview-state">
            <button class="btn btn-ghost retry-btn" @click="loadDevelopmentPreview(true)">Load investigation topics</button>
          </div>
          <template v-else>
            <section v-if="executableCandidates.length" class="engine-section">
              <h4>Evidence-linked rule matches ({{ executableCandidates.length }})</h4>
              <p class="engine-note">These are synthetic development candidates from the combined executable-rule collection. A matched draft rule is not a clinical recommendation.</p>
              <article v-for="item in executableCandidates" :key="item.code" class="suggestion-card">
                <div class="suggestion-topline">
                  <strong>{{ item.name || item.display_name || item.code }}</strong>
                  <span class="type-pill">{{ item.completion_status || "Record check needed" }}</span>
                </div>
                <p class="suggestion-reason">{{ item.selection_note || item.reason || "This candidate was linked to a matched evidence rule." }}</p>
                <small class="source-state">Triggered by {{ (item.triggered_by_rules || []).length }} matched rule(s) · Priority disease: {{ item.priority_disease || "not ranked" }}<span v-if="item.priority_score !== null && item.priority_score !== undefined"> · Stored screening score {{ Math.round(item.priority_score * 1000) / 10 }}%</span></small>
              </article>
              <details v-if="matchingExecutableRules.length" class="matched-rule-details">
                <summary>Matched source-linked draft rules ({{ matchingExecutableRules.length }})</summary>
                <article v-for="rule in matchingExecutableRules" :key="rule.code">
                  <strong>{{ rule.title_en || rule.code }}</strong>
                  <p>{{ rule.explanation_en || "A linked rule condition matched the saved development context." }}</p>
                  <small>{{ rule.approval_status || "draft" }} · {{ (rule.evidence || []).length }} retrieved evidence excerpt(s) · {{ rule.code }}</small>
                </article>
              </details>
            </section>
            <div v-if="diseaseSuggestions.length" class="suggestion-list">
              <article v-for="item in diseaseSuggestions" :key="item.rule_id" class="suggestion-card">
                <div class="suggestion-topline">
                  <strong>{{ item.name }}</strong>
                  <span class="type-pill">{{ statusLabel(item) }}</span>
                </div>
                <p class="suggestion-reason">{{ item.reason }}</p>
                <div v-if="item.matched_features?.length" class="matched-features">
                  <span v-for="feature in item.matched_features" :key="feature.field">
                    {{ feature.label }}: {{ formatValue(feature.value, feature.unit) }}
                  </span>
                </div>
                <p v-if="item.missing_inputs?.length" class="missing-inputs">
                  Not entered: {{ item.missing_inputs.join(", ") }}
                </p>
                <p v-else-if="item.status === 'available_from_existing_data' && item.present_inputs?.length" class="existing-inputs">
                  Uses existing result: {{ formatInputs(item.present_inputs) }}
                </p>
                <details class="evidence-details">
                  <summary>Evidence and rationale</summary>
                  <p><strong>{{ item.guideline_title }}</strong></p>
                  <a v-if="item.guideline_url" :href="item.guideline_url" target="_blank" rel="noopener noreferrer">Open guideline</a>
                  <p v-if="item.secondary_guideline_title">
                    <strong>{{ item.secondary_guideline_title }}</strong>
                    <a v-if="item.secondary_guideline_url" :href="item.secondary_guideline_url" target="_blank" rel="noopener noreferrer"> · Open source</a>
                  </p>
                  <blockquote v-for="(quote, index) in item.evidence_quotes || []" :key="index">{{ quote }}</blockquote>
                  <small v-for="(source, index) in item.source_references || []" :key="index" class="source-state">
                    {{ source.source_title }}<span v-if="source.page_reference"> · {{ source.page_reference }}</span>
                    <br>Review: {{ source.review_status || "not recorded" }} · Rights: {{ source.rights_review_status || "not recorded" }} · Metadata: {{ source.metadata_status || "not recorded" }}
                    <a v-if="source.source_url" :href="source.source_url" target="_blank" rel="noopener noreferrer"> · Open source</a>
                  </small>
                </details>
              </article>
            </div>
            <p v-else class="preview-state">No additional investigation topics were triggered by the entered values for this disease.</p>

            <details v-if="alreadyRecorded.length" class="already-details">
              <summary>Already represented in this assessment ({{ alreadyRecorded.length }})</summary>
              <ul>
                <li v-for="item in alreadyRecorded" :key="item.rule_id">
                  {{ item.name }}<span v-if="item.present_inputs?.length"> — {{ formatInputs(item.present_inputs) }}</span>
                </li>
              </ul>
            </details>
            <button class="btn btn-ghost retry-btn" @click="loadDevelopmentPreview(true)">Refresh preview</button>
          </template>
        </section>

        <section class="panel-section">
          <h3>Information to bring</h3>
          <ul class="check-list"><li v-for="item in steps.preparation" :key="item">{{ item }}</li></ul>
        </section>
        <section class="panel-section">
          <h3>Questions to discuss</h3>
          <ul class="check-list"><li v-for="item in steps.questions" :key="item">{{ item }}</li></ul>
        </section>

        <p class="quiet-note">Academic prototype · discussion topics, not test orders.</p>
        <button class="btn btn-primary add-btn" @click="addToRoadmap">{{ added ? "Added prompts to your roadmap ✓" : "Add preparation prompts to roadmap" }}</button>
        <router-link to="/progress" class="roadmap-link">View your progress history →</router-link>
      </aside>
    </transition>
  </teleport>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { NEXT_STEPS } from "../assets/nextSteps";
import { fetchDevRagPreview } from "../api/client";
import { useAuthStore } from "../store/auth";
import { useProgressStore } from "../store/progress";

const props = defineProps({
  open: { type: Boolean, default: false },
  diseaseId: { type: String, required: true },
  diseaseName: { type: String, required: true },
  assessmentId: { type: String, default: null },
});
defineEmits(["close"]);

const auth = useAuthStore();
const progressStore = useProgressStore();
const added = ref(false);
const developmentPreview = ref(null);
const previewLoading = ref(false);
const previewError = ref("");
const previewAssessmentId = ref(null);
const steps = computed(() => NEXT_STEPS[props.diseaseId] || { preparation: [], questions: [] });

const featurePayload = computed(() => developmentPreview.value?.feature_investigation_suggestions);
const diseaseSuggestions = computed(() =>
  featurePayload.value?.disease_suggestions?.[props.diseaseId] || []
);
const alreadyRecorded = computed(() =>
  featurePayload.value?.already_in_assessment?.[props.diseaseId] || []
);
const matchingExecutableRules = computed(() =>
  (developmentPreview.value?.suggestions || []).filter((item) =>
    (item.disease_keys || []).includes(props.diseaseId)
  )
);
const matchingRuleCodes = computed(() => new Set(
  matchingExecutableRules.value.map((item) => item.code)
));
const executableCandidates = computed(() =>
  (developmentPreview.value?.consolidated_investigation_candidates || []).filter((item) =>
    (item.triggered_by_rules || []).some((code) => matchingRuleCodes.value.has(code))
  )
);

function statusLabel(item) {
  if (item.mode === "optional_clarification") return "Optional follow-up";
  if (item.mode === "one_time_test_history_unknown") return "One-time test · history unknown";
  if (item.mode === "derived_from_inputs") return "Calculated from entered value";
  const labels = {
    not_in_assessment: "Not entered",
    partially_in_assessment: "Partially entered",
    history_not_captured: "Prior test history not captured",
    available_from_existing_data: "Can be calculated",
  };
  return labels[item.status] || "Matched to assessment";
}
function formatValue(value, unit) {
  if (value === null || value === undefined) return "not recorded";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  return `${value}${unit ? ` ${unit}` : ""}`;
}
function formatInputs(inputs) {
  return (inputs || []).map((item) =>
    `${item.label}: ${formatValue(item.value, item.unit)}`
  ).join(" · ");
}

async function loadDevelopmentPreview(force = false) {
  if (!props.assessmentId) {
    previewError.value = "Save an assessment before loading investigation topics.";
    return;
  }
  if (!force && previewAssessmentId.value === props.assessmentId && developmentPreview.value) return;

  previewLoading.value = true;
  previewError.value = "";
  try {
    const result = await fetchDevRagPreview(props.assessmentId);
    if (!result?.feature_investigation_suggestions?.disease_suggestions) {
      throw new Error("Feature-matched suggestions were not returned. Install the feature-aware backend patch and restart the API.");
    }
    developmentPreview.value = result;
    previewAssessmentId.value = props.assessmentId;
  } catch (error) {
    previewError.value = error?.response?.data?.detail || error.message || "The investigation preview failed.";
  } finally {
    previewLoading.value = false;
  }
}

watch(() => [props.open, props.assessmentId], ([isOpen, assessmentId]) => {
  if (!isOpen) return;
  added.value = false;
  if (assessmentId && (assessmentId !== previewAssessmentId.value || !developmentPreview.value)) {
    loadDevelopmentPreview();
  }
}, { immediate: true });

function addToRoadmap() {
  if (!auth.user?.id) return;
  progressStore.hydrate(auth.user.id);
  progressStore.addNextStepsForDisease(props.diseaseId);
  added.value = true;
}
</script>

<style scoped>
.panel-backdrop{position:fixed;inset:0;background:rgba(4,8,14,.62);backdrop-filter:blur(2px);z-index:90}
.panel{position:fixed;top:0;right:0;bottom:0;width:min(520px,96vw);z-index:91;border-radius:0;border-left:1px solid var(--border-glass-strong);overflow-y:auto;padding:34px 28px 40px}
.close-btn{position:absolute;top:16px;right:20px;background:none;border:0;color:var(--text-muted);font-size:1.8rem;line-height:1;padding:4px}
.panel h2{font-size:1.4rem;margin:8px 36px 12px 0}
.intro{font-size:.84rem;line-height:1.55;color:var(--text-secondary)}
.panel-section{margin:24px 0}
.panel-section h3{font-size:.86rem;color:var(--teal-soft);text-transform:uppercase;letter-spacing:.03em;margin-bottom:12px}
.check-list{display:flex;flex-direction:column;gap:10px;padding:0;margin:0;list-style:none}
.check-list li{font-size:.88rem;color:var(--text-secondary);padding-left:18px;position:relative;line-height:1.55}
.check-list li:before{content:"•";position:absolute;left:0;color:var(--teal-soft);font-weight:700}
.quiet-note{font-size:.7rem;color:var(--text-muted);margin-top:22px}
.add-btn{width:100%;margin-top:14px}
.roadmap-link{display:block;text-align:center;margin-top:14px;font-size:.82rem;color:var(--text-muted)}
.roadmap-link:hover{color:var(--teal-soft)}
.section-heading,.suggestion-topline{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.dev-badge,.type-pill{font-size:.63rem;letter-spacing:.03em;padding:4px 7px;border-radius:999px;border:1px solid var(--border-glass-strong);color:var(--text-muted);white-space:nowrap}
.preview-state{padding:12px;border:1px solid var(--border-glass);border-radius:10px;font-size:.82rem;line-height:1.5;color:var(--text-secondary)}
.preview-state.error{border-color:rgba(248,113,113,.45);color:#fca5a5}
.retry-btn{margin-top:10px}
.suggestion-list{display:flex;flex-direction:column;gap:10px}.engine-section{display:flex;flex-direction:column;gap:9px;margin:8px 0 16px}.engine-section h4{font-size:.78rem;color:var(--teal-soft);margin:0}.engine-note{font-size:.68rem;line-height:1.45;color:var(--text-muted)}.matched-rule-details{margin-top:8px;font-size:.72rem;color:var(--text-secondary)}.matched-rule-details summary{cursor:pointer;color:var(--teal-soft)}.matched-rule-details article{padding:9px 0;border-top:1px solid var(--border-glass)}.matched-rule-details article strong{font-size:.72rem}.matched-rule-details article p{margin:4px 0;font-size:.68rem;line-height:1.5}.matched-rule-details article small{font-size:.62rem;color:var(--text-muted)}
.suggestion-card{padding:13px;border:1px solid var(--border-glass);border-radius:11px;background:rgba(148,163,184,.035)}
.suggestion-topline strong{font-size:.87rem}
.suggestion-reason{font-size:.77rem;line-height:1.5;color:var(--text-secondary);margin:8px 0}
.matched-features{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}
.matched-features span{font-size:.66rem;padding:4px 7px;border-radius:999px;background:rgba(45,212,191,.08);color:var(--teal-soft)}
.missing-inputs,.existing-inputs{font-size:.7rem;color:var(--text-muted);margin-top:7px}
.evidence-details,.already-details{margin-top:10px;font-size:.72rem;color:var(--text-secondary)}
.evidence-details summary,.already-details summary{cursor:pointer;color:var(--teal-soft)}
.evidence-details p{margin:8px 0;line-height:1.45}
.evidence-details a{color:var(--teal-soft)}
.evidence-details blockquote{margin:8px 0;padding:7px 9px;border-left:2px solid var(--border-glass-strong);font-size:.68rem;color:var(--text-muted)}
.source-state{display:block;padding:7px 0;border-top:1px solid var(--border-glass);font-size:.64rem;line-height:1.45;color:var(--text-muted)}
.already-details ul{padding-left:18px;line-height:1.6}
@media(max-width:620px){.panel{padding:28px 18px 36px}}
.fade-enter-active,.fade-leave-active{transition:opacity .25s ease}
.fade-enter-from,.fade-leave-to{opacity:0}
.slide-enter-active,.slide-leave-active{transition:transform .32s cubic-bezier(.22,1,.36,1)}
.slide-enter-from,.slide-leave-to{transform:translateX(100%)}
</style>
