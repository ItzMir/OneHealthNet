<template>
  <div class="detail section" v-if="disease">
    <div class="container detail-inner">
      <router-link to="/results" class="back-link">&larr; Back to results</router-link>

      <div class="detail-header">
        <div>
          <span class="eyebrow">{{ disease.guideline }}</span>
          <h1>{{ disease.name }}</h1>
        </div>
        <RiskGauge v-if="personalResult && personalResult.risk !== null" :risk="personalResult.risk" :level="personalResult.level" :size="120" />
      </div>

      <p v-if="personalResult && personalResult.risk === null" class="unavailable-banner">
        This model is temporarily unavailable, so no personalized score could be calculated for this condition.
      </p>

      <p class="lead">{{ disease.description }}</p>

      <div class="detail-grid">
        <div class="glass-panel panel">
          <h2>{{ hasUsablePersonalResult ? "Your top contributing factors" : "Commonly evaluated factors" }}</h2>
          <ul class="factor-list">
            <li v-for="f in factorsToShow" :key="f">{{ f }}</li>
          </ul>
          <p v-if="!hasUsablePersonalResult" class="hint-note">
            Complete the <router-link to="/assessment">assessment</router-link> to see factors specific to your data.
          </p>
        </div>

        <div class="glass-panel panel">
          <h2>Recommendations</h2>
          <ul class="rec-list">
            <li v-for="rec in disease.recommendations" :key="rec.text">
              <span class="rec-tag">{{ rec.category }}</span>
              {{ rec.text }}
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
  <div v-else class="section container">
    <p>Loading...</p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue";

import { fetchDisease } from "../api/client";
import RiskGauge from "../components/RiskGauge.vue";
import { useAssessmentStore } from "../store/assessment";

const props = defineProps({ id: { type: String, required: true } });
const store = useAssessmentStore();

const disease = ref(null);

async function load() {
  disease.value = await fetchDisease(props.id);
}
onMounted(load);
watch(() => props.id, load);

const personalResult = computed(() => store.resultFor(props.id));
const hasUsablePersonalResult = computed(() => personalResult.value && personalResult.value.risk !== null);
const factorsToShow = computed(() =>
  hasUsablePersonalResult.value ? personalResult.value.top_factors : disease.value?.recommendations.map((r) => r.category) || []
);
</script>

<style scoped>
.detail-inner {
  max-width: 860px;
}

.back-link {
  display: inline-block;
  color: var(--text-muted);
  font-size: 0.86rem;
  margin-bottom: 22px;
}

.detail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 20px;
  flex-wrap: wrap;
}

.detail-header h1 {
  font-size: 2rem;
  margin-top: 8px;
}

.unavailable-banner {
  margin-top: 18px;
  padding: 12px 16px;
  border-radius: var(--radius-sm);
  background: rgba(251, 191, 36, 0.1);
  color: var(--risk-moderate);
  font-size: 0.85rem;
}

.lead {
  margin-top: 22px;
  font-size: 1rem;
  max-width: 720px;
}

.detail-grid {
  margin-top: 36px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 20px;
}

.panel {
  padding: 26px;
}

.panel h2 {
  font-size: 1.05rem;
  margin-bottom: 16px;
}

.factor-list li {
  padding: 9px 0;
  border-bottom: 1px solid var(--border-glass);
  font-size: 0.92rem;
}

.factor-list li:last-child {
  border-bottom: none;
}

.hint-note {
  margin-top: 14px;
  font-size: 0.82rem;
}

.rec-list li {
  padding: 10px 0;
  border-bottom: 1px solid var(--border-glass);
  font-size: 0.9rem;
  display: flex;
  gap: 10px;
  align-items: baseline;
}

.rec-list li:last-child {
  border-bottom: none;
}

.rec-tag {
  flex-shrink: 0;
  font-size: 0.68rem;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(45, 212, 191, 0.12);
  color: var(--teal-soft);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

@media (max-width: 720px) {
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
