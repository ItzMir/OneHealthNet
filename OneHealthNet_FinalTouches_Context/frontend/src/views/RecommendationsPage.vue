<template>
  <section class="recs section"><div class="container">
    <header class="section-head"><span class="eyebrow">Evidence-linked guidance</span><h1>Discussion topics from your <span class="gradient-text-animated">saved assessments</span></h1><p class="section-sub">Topics appear only when an approved clinical rule matches structured patient context and retrieves linked, approved guideline excerpts. A rule may use model-attribution signals as optional additional context. Every item remains subject to clinician review.</p></header>
    <div v-if="loading" class="empty-state glass-panel">Loading your saved evidence matches…</div>
    <p v-else-if="error" class="error-note">{{ error }}</p>
    <div v-else-if="!cards.length" class="empty-state glass-panel"><h2>No evidence-linked topics available</h2><p>{{ emptyMessage }}</p><router-link to="/assessment" class="btn btn-primary">Complete an assessment</router-link></div>
    <div v-else class="guidance-list"><article v-for="card in cards" :key="card.key" class="guidance-card glass-panel"><div class="card-meta"><span>{{ card.diseaseName }}</span><span>{{ formatDate(card.date) }}</span></div><span class="category-tag">{{ card.item.category.replaceAll('_',' ') }}</span><h2>{{ card.item.title }}</h2><p>{{ card.item.explanation }}</p><p class="trigger" v-if="card.item.triggering_features?.length">Matched observed model signals: {{ card.item.triggering_features.map(row => `${row.feature_name} (${row.direction})`).join(', ') }}</p><div class="review-note">Evidence match found. This discussion topic is not a test order or referral and must be reviewed in the clinical workflow.</div><div v-for="source in card.item.evidence" :key="source.excerpt_id" class="evidence"><strong>{{ source.source_title }}</strong><span>{{ source.issuing_organization }} · {{ source.version }} · {{ source.jurisdiction }} · {{ source.page_reference || 'Page not specified' }}</span><p>{{ source.excerpt }}</p><a v-if="source.source_url" :href="source.source_url" target="_blank" rel="noopener noreferrer">Open source document</a></div></article></div>
  </div></section>
</template>
<script setup>
import { computed, onMounted, ref } from "vue";
import { fetchAssessmentHistory } from "../api/client";
const history = ref([]); const loading = ref(true); const error = ref("");
onMounted(async () => { try { const data = await fetchAssessmentHistory(20); history.value = data.items || []; } catch (e) { error.value = e?.response?.data?.detail || e.message || "Could not load evidence-linked guidance."; } finally { loading.value = false; } });
const cards = computed(() => history.value.flatMap((assessment) => {
  return (assessment.results || []).flatMap((result) => {
    return (result.evidence_guidance?.items || []).map((item) => ({
      key: `${assessment.id}-${result.disease}-${item.code}`,
      diseaseName: result.name,
      date: assessment.created_at,
      item,
    }));
  });
}));
const emptyMessage = computed(() => history.value.length ? "No clinician-approved rule matched the structured context in your saved assessments, or no approved excerpts are available. Model attributions are optional rule filters, not a required eligibility signal. The system will not invent test or specialist suggestions." : "No saved assessment is available yet.");
function formatDate(value) { const date = new Date(value); return Number.isNaN(date.getTime()) ? "" : date.toLocaleString(); }
</script>
<style scoped>
.section-head{max-width:760px;margin-bottom:28px}.section-head h1{font-size:2rem;margin:10px 0}.section-sub{font-size:.9rem;line-height:1.65;color:var(--text-secondary)}.empty-state{max-width:620px;margin:24px auto;padding:34px;text-align:center}.error-note{color:var(--risk-moderate)}.guidance-list{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}.guidance-card{padding:22px}.card-meta{display:flex;justify-content:space-between;gap:12px;color:var(--text-muted);font-size:.72rem}.category-tag{display:inline-block;margin-top:12px;color:var(--teal-soft);font-size:.68rem;text-transform:uppercase}.guidance-card h2{font-size:1.05rem;margin:8px 0}.guidance-card p{font-size:.85rem;line-height:1.6}.trigger{margin-top:10px;color:var(--text-muted)}.review-note{margin-top:12px;padding:10px;border:1px solid var(--border-glass);border-radius:9px;color:var(--risk-moderate);font-size:.78rem;line-height:1.5}.evidence{margin-top:12px;padding:12px;border-radius:9px;background:rgba(148,178,220,.06)}.evidence strong,.evidence span{display:block}.evidence strong{font-size:.8rem}.evidence span{font-size:.7rem;color:var(--text-muted);margin:4px 0}.evidence p{font-size:.78rem}.evidence a{display:inline-block;margin-top:8px;color:var(--teal-soft);font-size:.76rem}@media(max-width:760px){.guidance-list{grid-template-columns:1fr}}
</style>
