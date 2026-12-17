<template>
  <div v-if="disease" class="detail section"><div class="container detail-inner">
    <router-link :to="{ name: 'results', query: route.query.assessment ? { assessment: route.query.assessment } : {} }" class="back-link">← Back to saved results</router-link>
    <header class="detail-header"><div><span class="eyebrow">Model screening output</span><h1>{{ disease.name }}</h1><p class="lead">{{ disease.description }}</p></div><RiskGauge v-if="personalResult && personalResult.risk !== null" :risk="personalResult.risk" :level="personalResult.level" :size="120" /></header>
    <section v-if="personalResult?.explanations" class="glass-panel explanation-method">
      <strong>Attribution method: {{ personalResult.explanations.method || 'Unavailable' }}</strong>
      <p v-if="personalResult.explanations.warning" class="method-warning">{{ personalResult.explanations.warning }}</p>
      <p v-else>Attributions describe model sensitivity relative to the stated reference; they are not causal effects or clinical test indications.</p>
      <p v-if="personalResult.explanations.additivity_check" class="method-detail">
        SHAP check: model probability {{ personalResult.explanations.additivity_check.predicted_probability }} · expected value + attributions {{ personalResult.explanations.additivity_check.expected_plus_attributions }} · residual {{ personalResult.explanations.additivity_check.absolute_residual }}.
      </p>
    </section>
    <div v-if="personalResult?.explanations" class="detail-grid">
      <section class="glass-panel panel"><h2>Inputs associated with a higher model output</h2><p v-if="!personalResult.explanations.top_positive?.length" class="empty-note">No eligible observed input was available for this category.</p><div v-for="item in personalResult.explanations.top_positive" :key="item.feature_code" class="attribution-row"><div><strong>{{ item.feature_name }}</strong><small>{{ item.feature_code }} · input {{ item.input_value }}</small></div><b class="positive">+{{ item.percentage_points }} pp</b></div></section>
      <section class="glass-panel panel"><h2>Inputs associated with a lower model output</h2><p v-if="!personalResult.explanations.top_negative?.length" class="empty-note">No eligible observed input was available for this category.</p><div v-for="item in personalResult.explanations.top_negative" :key="item.feature_code" class="attribution-row"><div><strong>{{ item.feature_name }}</strong><small>{{ item.feature_code }} · input {{ item.input_value }}</small></div><b class="negative">{{ item.percentage_points }} pp</b></div></section>
    </div>
    <section class="glass-panel panel guidance-panel"><h2>Evidence-linked discussion topics</h2><p class="panel-intro">Structured patient context and clinician-authored rules determine eligibility. Model attribution may provide optional additional context; it does not itself decide that a test or referral is needed.</p>
      <div v-if="personalResult?.evidence_guidance?.items?.length"><p class="review-note">These topics matched a clinician-approved rule and approved source excerpts. The generated set is awaiting final clinician review; it is not a test order.</p><article v-for="item in personalResult.evidence_guidance.items" :key="item.code" class="guidance-item"><span class="category-tag">{{ item.category.replaceAll('_',' ') }}</span><h3>{{ item.title }}</h3><p>{{ item.explanation }}</p><p v-if="item.triggering_features?.length" class="trigger-note">Matched model signals: {{ item.triggering_features.map(x => x.feature_name).join(', ') }}</p><div v-for="evidence in item.evidence" :key="evidence.excerpt_id" class="evidence"><strong>{{ evidence.source_title }}</strong><span>{{ evidence.issuing_organization }} · {{ evidence.version }} · {{ evidence.page_reference || 'Page not specified' }}</span><p>{{ evidence.excerpt }}</p><a v-if="evidence.source_url" :href="evidence.source_url" target="_blank" rel="noopener noreferrer">Open source</a></div></article></div>
      <p v-else class="empty-note">{{ personalResult?.evidence_guidance?.message || 'No approved evidence-linked discussion topics are available for this saved assessment.' }}</p>
    </section>
    <section v-if="personalResult?.explanations?.limitations?.length" class="glass-panel panel limitations"><h2>Explanation limitations</h2><ul><li v-for="note in personalResult.explanations.limitations" :key="note">{{ note }}</li></ul></section>
    <p v-if="!personalResult" class="empty-note">No saved result for this condition is loaded. Return to Results and reload your latest assessment.</p>
  </div></div>
  <div v-else class="section container"><p>Loading condition information…</p></div>
</template>
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { fetchDisease } from "../api/client";
import RiskGauge from "../components/RiskGauge.vue";
import { useAssessmentStore } from "../store/assessment";
const props = defineProps({ id: { type: String, required: true } });
const store = useAssessmentStore();
const route = useRoute();
const disease = ref(null);
async function load() { disease.value = await fetchDisease(props.id); }
async function loadSelectedAssessment() {
  const selectedId = typeof route.query.assessment === "string" ? route.query.assessment : null;
  if (selectedId) await store.loadAssessment(selectedId);
  else await store.loadLatestAssessment();
}
onMounted(async () => { await loadSelectedAssessment(); await load(); });
watch(() => props.id, load);
watch(() => route.query.assessment, loadSelectedAssessment);
const personalResult = computed(() => store.resultFor(props.id));
</script>
<style scoped>
.detail-inner{max-width:980px}.explanation-method{margin-top:20px;padding:16px 20px}.explanation-method strong{font-size:.86rem}.explanation-method p{margin-top:6px;font-size:.8rem;line-height:1.5;color:var(--text-secondary)}.explanation-method .method-warning{color:var(--risk-moderate)}.method-detail{font-family:var(--font-mono);font-size:.72rem!important}.back-link{display:inline-block;margin-bottom:22px;color:var(--text-muted);font-size:.85rem}.detail-header{display:flex;align-items:center;justify-content:space-between;gap:22px;flex-wrap:wrap}.detail-header h1{font-size:2rem;margin-top:8px}.lead{margin-top:12px;max-width:700px;font-size:.95rem;line-height:1.65}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:28px}.panel{padding:24px;margin-top:18px}.panel h2{font-size:1.05rem;margin-bottom:14px}.attribution-row{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-bottom:1px solid var(--border-glass)}.attribution-row strong{display:block;font-size:.87rem}.attribution-row small{display:block;margin-top:4px;color:var(--text-muted);font-size:.72rem}.positive{color:var(--risk-high);white-space:nowrap}.negative{color:var(--teal-soft);white-space:nowrap}.empty-note{font-size:.85rem;color:var(--text-muted);line-height:1.6}.panel-intro{font-size:.84rem;color:var(--text-secondary);line-height:1.6}.review-note{margin:12px 0;padding:10px 12px;border:1px solid var(--border-glass);border-radius:10px;color:var(--risk-moderate);font-size:.82rem}.guidance-item{padding:18px 0;border-bottom:1px solid var(--border-glass)}.guidance-item h3{margin:8px 0;font-size:1rem}.guidance-item p{font-size:.85rem;line-height:1.6}.category-tag{font-size:.68rem;text-transform:uppercase;color:var(--teal-soft)}.trigger-note{margin-top:8px;color:var(--text-muted)}.evidence{margin-top:12px;padding:12px;border-radius:10px;background:rgba(148,178,220,.06)}.evidence strong,.evidence span{display:block}.evidence strong{font-size:.83rem}.evidence span{font-size:.72rem;color:var(--text-muted);margin:4px 0}.evidence p{font-size:.8rem}.evidence a{display:inline-block;margin-top:8px;color:var(--teal-soft);font-size:.78rem}.limitations ul{padding-left:18px}.limitations li{margin:7px 0;font-size:.8rem;color:var(--text-secondary);line-height:1.5}@media(max-width:720px){.detail-grid{grid-template-columns:1fr}}
</style>
