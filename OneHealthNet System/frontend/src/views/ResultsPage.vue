<template>
  <div class="results section">
    <div class="container">
      <div v-if="store.loadingSaved" class="empty-state glass-panel"><h2>Loading your saved results…</h2><p>Retrieving your latest assessment from your patient record.</p></div>
      <div v-else-if="!store.hasResults" class="empty-state glass-panel"><h2>No saved assessment yet</h2><p>Complete an assessment to create your first saved screening record.</p><router-link to="/assessment" class="btn btn-primary">Start assessment</router-link></div>
      <template v-else>
        <div class="section-head"><span class="eyebrow">Saved assessment · {{ formatDate(store.assessmentCreatedAt) }}</span><h1>Your seven-disease <span class="gradient-text-animated">screening profile</span></h1><p class="section-sub">These results have been saved to your authenticated patient record. Select a condition to inspect the observed model-attribution signals.</p></div>
        <div class="results-grid">
          <TiltCard v-for="result in store.sortedResults" :key="result.disease">
            <article class="result-card glass-panel glass-panel--hover" :class="{ unavailable: result.risk === null }">
              <router-link :to="{ path: `/disease/${result.disease}`, query: store.assessmentId ? { assessment: store.assessmentId } : {} }" class="card-clickzone">
                <template v-if="result.risk !== null"><RiskGauge :risk="result.risk" :level="result.level"/><h3>{{ result.name }}</h3><div class="factor-tags"><span v-for="factor in result.top_factors" :key="factor" class="factor-tag">{{ factor }}</span></div></template>
                <template v-else><h3>{{ result.name }}</h3><p class="unavailable-text">No estimate returned</p></template>
              </router-link>
              <button v-if="result.risk !== null" class="next-steps-btn" @click="openPanel(result)">Appointment preparation →</button>
            </article>
          </TiltCard>
        </div>
        <div class="disclaimer glass-panel"><p>These are cross-sectional screening estimates from a research-stage model, not diagnoses or predictions of future disease. The selected attribution method (Integrated Gradients or SHAP, where configured) describes model sensitivity, not causation or a clinical test indication. Any evidence-matched discussion topic remains subject to clinician review.</p><router-link to="/progress" class="roadmap-cta">View saved screening history →</router-link></div>
        <p v-if="store.error" class="error-text">{{ store.error }}</p>
      </template>
    </div>
    <NextStepsPanel v-if="activeDisease" :open="panelOpen" :disease-id="activeDisease.disease" :disease-name="activeDisease.name" @close="panelOpen = false" />
  </div>
</template>
<script setup>
import { onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import NextStepsPanel from "../components/NextStepsPanel.vue";
import RiskGauge from "../components/RiskGauge.vue";
import TiltCard from "../components/TiltCard.vue";
import { useAssessmentStore } from "../store/assessment";
const store = useAssessmentStore();
const route = useRoute();
const panelOpen = ref(false);
const activeDisease = ref(null);
async function loadRouteAssessment() {
  const selectedId = typeof route.query.assessment === "string" ? route.query.assessment : null;
  if (selectedId) await store.loadAssessment(selectedId);
  else await store.loadLatestAssessment();
}
onMounted(loadRouteAssessment);
watch(() => route.query.assessment, loadRouteAssessment);
function openPanel(result) { activeDisease.value = result; panelOpen.value = true; }
function formatDate(value) { if (!value) return "Saved"; const date = new Date(value); return Number.isNaN(date.getTime()) ? "Saved" : date.toLocaleString(); }
</script>
<style scoped>
.empty-state{max-width:520px;margin:36px auto;padding:38px;text-align:center;display:flex;flex-direction:column;align-items:center;gap:14px}.section-head{max-width:680px;margin-bottom:36px}.section-head h1{font-size:2rem;margin-top:10px}.section-sub{margin-top:12px}.results-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}.result-card{padding:24px 18px;display:flex;flex-direction:column;align-items:center;gap:14px;text-align:center}.card-clickzone{display:flex;flex-direction:column;align-items:center;gap:12px;width:100%}.result-card h3{font-size:1rem}.unavailable{opacity:.6}.unavailable-text{font-size:.8rem;color:var(--text-muted)}.factor-tags{display:flex;flex-wrap:wrap;justify-content:center;gap:6px}.factor-tag{font-size:.68rem;padding:4px 8px;border:1px solid var(--border-glass);border-radius:999px;color:var(--text-muted)}.next-steps-btn{width:100%;margin-top:4px;padding:8px;background:none;border:0;border-top:1px solid var(--border-glass);color:var(--teal-soft);font-size:.8rem}.disclaimer{margin-top:28px;padding:18px 22px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}.disclaimer p{max-width:760px;font-size:.82rem;line-height:1.6}.roadmap-cta{font-size:.84rem;color:var(--teal-soft);white-space:nowrap}.error-text{margin-top:12px;color:var(--risk-moderate)}@media(max-width:980px){.results-grid{grid-template-columns:repeat(2,1fr)}}@media(max-width:560px){.results-grid{grid-template-columns:1fr}}
</style>
