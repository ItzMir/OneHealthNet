<template>
  <div class="results section">
    <div class="container">
      <div v-if="!store.hasResults" class="empty-state glass-panel">
        <h2>No assessment yet</h2>
        <p>Complete the assessment first to see your seven-disease risk profile.</p>
        <router-link to="/assessment" class="btn btn-primary">Start assessment</router-link>
      </div>

      <template v-else>
        <div class="section-head">
          <span class="eyebrow">Your results</span>
          <h1>Your seven-disease <span class="gradient-text-animated">risk profile</span></h1>
          <p class="section-sub">
            Sorted from highest to lowest. Tap a card for the factors behind that score, or open
            "Next steps" for the specific tests and doctor to see about it.
          </p>
        </div>

        <div class="results-grid">
          <TiltCard v-for="r in store.sortedResults" :key="r.disease">
            <div class="result-card glass-panel glass-panel--hover" :class="{ 'result-card--unavailable': r.risk === null }">
              <router-link :to="`/disease/${r.disease}`" class="card-clickzone">
                <template v-if="r.risk !== null">
                  <RiskGauge :risk="r.risk" :level="r.level" />
                  <h3>{{ r.name }}</h3>
                  <div class="factor-tags">
                    <span v-for="f in r.top_factors" :key="f" class="factor-tag">{{ f }}</span>
                  </div>
                </template>
                <template v-else>
                  <div class="unavailable-icon" aria-hidden="true">
                    <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/></svg>
                  </div>
                  <h3>{{ r.name }}</h3>
                  <p class="unavailable-text">Model temporarily unavailable</p>
                </template>
              </router-link>
              <button v-if="r.risk !== null" class="next-steps-btn" @click="openPanel(r)">
                Next steps &rarr;
              </button>
            </div>
          </TiltCard>
        </div>

        <div class="disclaimer glass-panel">
          <p>
            This is a research and education screening tool, not a medical diagnosis. Share these
            results with a clinician for interpretation and next steps.
          </p>
          <router-link to="/progress" class="roadmap-cta">View your progress roadmap &rarr;</router-link>
        </div>
      </template>
    </div>

    <NextStepsPanel
      v-if="activeDisease"
      :open="panelOpen"
      :disease-id="activeDisease.disease"
      :disease-name="activeDisease.name"
      @close="panelOpen = false"
    />
  </div>
</template>

<script setup>
import { ref } from "vue";

import NextStepsPanel from "../components/NextStepsPanel.vue";
import RiskGauge from "../components/RiskGauge.vue";
import TiltCard from "../components/TiltCard.vue";
import { useAssessmentStore } from "../store/assessment";

const store = useAssessmentStore();

const panelOpen = ref(false);
const activeDisease = ref(null);

function openPanel(disease) {
  activeDisease.value = disease;
  panelOpen.value = true;
}
</script>

<style scoped>
.empty-state {
  max-width: 480px;
  margin: 40px auto;
  padding: 40px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}

.section-head {
  max-width: 640px;
  margin-bottom: 40px;
}

.section-head h1 {
  font-size: 2rem;
  margin-top: 10px;
}

.section-sub {
  margin-top: 12px;
}

.results-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 18px;
}

.result-card {
  padding: 26px 20px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  text-align: center;
}

.card-clickzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  width: 100%;
}

.result-card h3 {
  font-size: 1rem;
}

.result-card--unavailable {
  opacity: 0.55;
}

.unavailable-icon {
  color: var(--text-muted);
}

.unavailable-text {
  font-size: 0.78rem;
  color: var(--text-muted);
}

.factor-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  justify-content: center;
}

.factor-tag {
  font-size: 0.7rem;
  padding: 4px 9px;
  border-radius: 999px;
  border: 1px solid var(--border-glass);
  color: var(--text-muted);
}

.next-steps-btn {
  margin-top: 4px;
  padding: 7px 4px;
  background: none;
  border: none;
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--teal-soft);
  border-top: 1px solid var(--border-glass);
  width: 100%;
  transition: color 0.2s ease;
}

.next-steps-btn:hover {
  color: var(--teal);
}

.disclaimer {
  margin-top: 30px;
  padding: 18px 22px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

.disclaimer p {
  font-size: 0.82rem;
  max-width: 640px;
}

.roadmap-cta {
  font-size: 0.85rem;
  font-weight: 600;
  color: var(--teal-soft);
  white-space: nowrap;
}

.roadmap-cta:hover {
  color: var(--teal);
}

@media (max-width: 980px) {
  .results-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 560px) {
  .results-grid {
    grid-template-columns: 1fr;
  }
}
</style>
