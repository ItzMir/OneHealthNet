<template>
  <div class="progress-page section">
    <div class="container">
      <div class="section-head">
        <span class="eyebrow">Your progress</span>
        <h1>Your roadmap <span class="gradient-text-animated">forward</span></h1>
        <p class="section-sub">
          Tracks how your risk profile changes over time and turns your results into concrete next
          steps you can check off — tests to get, who to see, and what to change day to day.
        </p>
      </div>

      <div v-if="!progressStore.hasHistory" class="empty-state glass-panel">
        <h2>No assessments logged yet</h2>
        <p>Complete an assessment to start tracking your progress over time.</p>
        <router-link to="/assessment" class="btn btn-primary">Start your assessment</router-link>
      </div>

      <template v-else>
        <div class="trend-grid">
          <div v-for="r in latestResults" :key="r.disease" class="trend-card glass-panel glass-panel--hover">
            <div class="trend-top">
              <span class="trend-name">{{ r.name }}</span>
              <TrendArrow :trend="progressStore.trendFor(r.disease)" />
            </div>
            <div class="trend-value" :class="levelClass(r.level)">
              {{ r.risk !== null ? Math.round(r.risk * 100) + '%' : '—' }}
            </div>
            <span class="trend-level">{{ r.level }}</span>
          </div>
        </div>

        <div class="roadmap-grid">
          <div class="glass-panel roadmap-panel">
            <div class="roadmap-header">
              <h2>Your checklist</h2>
              <span class="completion-badge">{{ progressStore.completionPct }}% complete</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill" :style="{ width: progressStore.completionPct + '%' }"></div>
            </div>

            <div v-if="!progressStore.actionItems.length" class="no-actions">
              Nothing here yet — items appear automatically for any condition scoring Moderate risk or
              above, or you can add them from a disease's "Next steps" panel on your results page.
            </div>

            <div v-for="cat in categories" :key="cat.key" class="roadmap-category">
              <template v-if="progressStore.actionsByCategory[cat.key]?.length">
                <h4>{{ cat.label }}</h4>
                <label v-for="item in progressStore.actionsByCategory[cat.key]" :key="item.id" class="roadmap-item" :class="{ done: item.done }">
                  <input type="checkbox" :checked="item.done" @change="progressStore.toggleAction(item.id)" />
                  <span class="item-text">
                    {{ item.text }}
                    <span v-if="item.note" class="item-note">{{ item.note }}</span>
                  </span>
                </label>
              </template>
            </div>
          </div>

          <div class="side-col">
            <div class="glass-panel awareness-panel">
              <h2>Keep in mind</h2>
              <ul class="awareness-list">
                <li v-for="note in awarenessNotes" :key="note">{{ note }}</li>
              </ul>
            </div>

            <div class="glass-panel history-panel">
              <h2>Assessment history</h2>
              <ul class="history-list">
                <li v-for="(entry, i) in reversedHistory" :key="entry.timestamp">
                  <span class="history-date">{{ formatDate(entry.timestamp) }}</span>
                  <span class="history-summary">{{ summarize(entry.results) }}</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue";

import TrendArrow from "../components/TrendArrow.vue";
import { AWARENESS_NOTES } from "../assets/nextSteps";
import { useProgressStore } from "../store/progress";

const progressStore = useProgressStore();
onMounted(() => progressStore.hydrate());

const awarenessNotes = AWARENESS_NOTES;

const categories = [
  { key: "test", label: "Tests to get" },
  { key: "doctor", label: "Doctor visits" },
  { key: "medication", label: "Medications & monitoring" },
  { key: "lifestyle", label: "Lifestyle actions" },
];

const latestResults = computed(() => progressStore.latestAssessment?.results || []);
const reversedHistory = computed(() => [...progressStore.assessmentHistory].reverse().slice(0, 10));

function levelClass(level) {
  return `level-${(level || "").toLowerCase().replace(" ", "-")}`;
}

function formatDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

function summarize(results) {
  const highest = [...results].filter((r) => r.risk !== null).sort((a, b) => b.risk - a.risk)[0];
  if (!highest) return "No usable results";
  return `Highest: ${highest.name} (${Math.round(highest.risk * 100)}%)`;
}
</script>

<style scoped>
.section-head {
  max-width: 680px;
  margin-bottom: 36px;
}

.section-head h1 {
  font-size: 2.1rem;
  margin-top: 10px;
}

.section-sub {
  margin-top: 12px;
}

.empty-state {
  max-width: 480px;
  margin: 20px auto;
  padding: 40px;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
}

.trend-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 12px;
  margin-bottom: 32px;
}

.trend-card {
  padding: 18px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.trend-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.trend-name {
  font-size: 0.72rem;
  color: var(--text-muted);
  line-height: 1.3;
}

.trend-value {
  font-family: var(--font-display);
  font-size: 1.6rem;
  font-weight: 700;
}

.level-low { color: var(--risk-low); }
.level-moderate { color: var(--risk-moderate); }
.level-high { color: var(--risk-high); }
.level-very-high { color: var(--risk-veryhigh); }
.level-unavailable { color: var(--text-muted); }

.trend-level {
  font-size: 0.72rem;
  color: var(--text-muted);
}

.roadmap-grid {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: 20px;
}

.roadmap-panel {
  padding: 28px;
}

.roadmap-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.roadmap-header h2 {
  font-size: 1.15rem;
}

.completion-badge {
  font-family: var(--font-mono);
  font-size: 0.8rem;
  color: var(--teal-soft);
}

.progress-track {
  margin-top: 14px;
  margin-bottom: 22px;
  height: 6px;
  border-radius: 6px;
  background: rgba(148, 178, 220, 0.14);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--teal), var(--blue), var(--violet));
  transition: width 0.4s ease;
}

.no-actions {
  font-size: 0.86rem;
  color: var(--text-muted);
  padding: 16px 0;
}

.roadmap-category {
  margin-bottom: 22px;
}

.roadmap-category h4 {
  font-size: 0.78rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.03em;
  margin-bottom: 10px;
}

.roadmap-item {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 0;
  cursor: pointer;
  border-bottom: 1px solid var(--border-glass);
}

.roadmap-item:last-child {
  border-bottom: none;
}

.roadmap-item input {
  width: auto;
  margin-top: 3px;
  accent-color: var(--teal);
}

.item-text {
  font-size: 0.88rem;
  color: var(--text-secondary);
}

.roadmap-item.done .item-text {
  color: var(--text-muted);
  text-decoration: line-through;
}

.item-note {
  display: block;
  font-size: 0.78rem;
  color: var(--text-muted);
  margin-top: 3px;
}

.side-col {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.awareness-panel, .history-panel {
  padding: 24px;
}

.awareness-panel h2, .history-panel h2 {
  font-size: 1.05rem;
  margin-bottom: 14px;
}

.awareness-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.awareness-list li {
  font-size: 0.84rem;
  color: var(--text-secondary);
  padding-left: 16px;
  position: relative;
  line-height: 1.5;
}

.awareness-list li::before {
  content: "!";
  position: absolute;
  left: 0;
  color: var(--risk-moderate);
  font-weight: 700;
  font-size: 0.8rem;
}

.history-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.history-list li {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: 0.82rem;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--border-glass);
}

.history-list li:last-child {
  border-bottom: none;
}

.history-date {
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 0.74rem;
}

.history-summary {
  color: var(--text-secondary);
}

@media (max-width: 1100px) {
  .trend-grid {
    grid-template-columns: repeat(4, 1fr);
  }
  .roadmap-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .trend-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
