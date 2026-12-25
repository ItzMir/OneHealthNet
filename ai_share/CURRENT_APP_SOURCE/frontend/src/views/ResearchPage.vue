<template>
  <div class="research section">
    <div class="container">
      <div class="section-head">
        <span class="eyebrow">Research</span>
        <h1>Methodology and model <span class="gradient-text-animated">performance</span></h1>
        <p class="section-sub">
          Built using NHANES 2013–2018 training data and evaluated
          retrospectively on the NHANES 2021–2023 cohort.
          The later cohort was consulted during model development
          and is not an untouched independent test set.
        </p>
      </div>

      <div class="chart-panel glass-panel">
        <h2>AUROC by disease — NHANES 2021–2023</h2>
        <div class="bar-chart">
          <div v-for="row in metricRows" :key="row.disease" class="bar-row">
            <span class="bar-label">{{ row.name }}</span>
            <div class="bar-track">
              <div class="bar-fill" :style="{ width: (row.test_auroc || 0) * 100 + '%' }">
                <span class="bar-value">{{ formatPct(row.test_auroc) }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="glass-panel table-panel">
        <table>
          <thead>
            <tr>
              <th>Disease</th>
              <th>Best model</th>
              <th>AUROC</th>
              <th>AUPRC</th>
              <th>Samples</th>
              <th>Prevalence</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in metricRows" :key="row.disease">
              <td class="disease-cell">{{ row.name }}</td>
              <td><span class="model-tag">{{ formatModel(row.best_model) }}</span></td>
              <td>{{ formatPct(row.test_auroc) }}</td>
              <td>{{ formatPct(row.test_auprc) }}</td>
              <td>{{ row.n_samples?.toLocaleString() ?? "—" }}</td>
              <td>{{ formatPct(row.prevalence) }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="section-head second-head">
        <span class="eyebrow">Methodology</span>
        <h2>How every prediction is built</h2>
      </div>

      <div class="methodology-grid">
        <div class="glass-panel method-card glass-panel--hover">
          <span class="method-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 4h16v4H4zM4 10h10v4H4zM4 16h14v4H4z"/></svg>
          </span>
          <h3>Dataset</h3>
          <p>
            Curated NHANES 2013-2018 training data with a later 2021-2023 external
            validation cohort. The predictor union contains 104 raw NHANES features drawn
            from demographics, body measures, vitals, laboratory data, questionnaires,
            lipids, CBC, insulin, hs-CRP, urine ACR, and related components.
          </p>
        </div>
        <div class="glass-panel method-card glass-panel--hover">
          <span class="method-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2 3 7v6c0 5 4 8.5 9 9 5-.5 9-4 9-9V7z"/></svg>
          </span>
          <h3>Leakage prevention</h3>
          <p>
            Each disease's predictor set excludes every variable used to define its own
            label. The diabetes model, for example, never sees HbA1c, fasting glucose, or
            a prior diabetes diagnosis — only the features that would realistically be
            available before a diagnosis exists.
          </p>
        </div>
        <div class="glass-panel method-card glass-panel--hover">
          <span class="method-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="6" cy="6" r="2.4"/><circle cx="18" cy="6" r="2.4"/><circle cx="12" cy="18" r="2.4"/><path d="M8 7l6 9M16 7l-6 9M8.4 6h7.2"/></svg>
          </span>
          <h3>Final deployment</h3>
          <p>
            OneHealth-Net is a shared multi-task transformer with disease-specific leakage
            masks and prediction heads. Four independently trained seeds (42, 123, 456, 789)
            are averaged at inference time to form the final deployed predictor.
          </p>
        </div>
        <div class="glass-panel method-card glass-panel--hover">
          <span class="method-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 2v4M12 18v4M4.9 4.9l2.8 2.8M16.3 16.3l2.8 2.8M2 12h4M18 12h4M4.9 19.1l2.8-2.8M16.3 7.7l2.8-2.8"/></svg>
          </span>
          <h3>Explainability</h3>
          <p>
            Every prediction surfaces a lightweight model-sensitivity signal derived from the
            deployed neural model. It is intended for context, not as a causal explanation or SHAP value.
          </p>
        </div>
      </div>

      <div class="disclaimer glass-panel">
        <p>
          Metrics shown are from the NHANES 2021-2023 external validation cohort.
          Prevalence reflects the labeled external-validation sample, not the general population.
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";

import { fetchResearchMetrics } from "../api/client";
import { DISEASE_DISPLAY_NAMES } from "../assets/diseaseNames";

const metrics = ref({});

onMounted(async () => {
  metrics.value = await fetchResearchMetrics();
});

const metricRows = computed(() =>
  Object.entries(metrics.value)
    .map(([labelKey, row]) => ({
      ...row,
      name: DISEASE_DISPLAY_NAMES[row.disease] || row.disease,
    }))
    .sort((a, b) => (b.test_auroc || 0) - (a.test_auroc || 0))
);

function formatPct(v) {
  return v == null ? "—" : `${Math.round(v * 100)}%`;
}

function formatModel(name) {
  if (name === "OneHealth-Net v3 (4-seed ensemble)") return "OneHealth-Net v3 · 4-seed ensemble";
  return name;
}
</script>

<style scoped>
.section-head {
  max-width: 660px;
  margin-bottom: 32px;
}

.second-head {
  margin-top: 56px;
}

.section-head h1,
.section-head h2 {
  font-size: 2rem;
  margin-top: 10px;
}

.section-sub {
  margin-top: 12px;
}

.chart-panel {
  padding: 30px;
  margin-bottom: 24px;
}

.chart-panel h2 {
  font-size: 1.05rem;
  margin-bottom: 22px;
}

.bar-chart {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.bar-row {
  display: grid;
  grid-template-columns: 180px 1fr;
  align-items: center;
  gap: 14px;
}

.bar-label {
  font-size: 0.84rem;
  color: var(--text-secondary);
}

.bar-track {
  height: 26px;
  border-radius: 8px;
  background: rgba(148, 178, 220, 0.1);
  overflow: hidden;
}

.bar-fill {
  height: 100%;
  min-width: 44px;
  border-radius: 8px;
  background: linear-gradient(90deg, var(--teal), var(--blue));
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding-right: 10px;
  transition: width 0.6s cubic-bezier(0.22, 1, 0.36, 1);
}

.bar-value {
  font-family: var(--font-mono);
  font-size: 0.72rem;
  color: #04141a;
  font-weight: 600;
}

.table-panel {
  padding: 8px;
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  min-width: 620px;
}

th,
td {
  text-align: left;
  padding: 14px 18px;
  font-size: 0.88rem;
}

th {
  color: var(--text-muted);
  font-weight: 500;
  font-size: 0.76rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  border-bottom: 1px solid var(--border-glass);
}

tbody tr {
  border-bottom: 1px solid var(--border-glass);
}

tbody tr:last-child {
  border-bottom: none;
}

.disease-cell {
  font-weight: 600;
}

.model-tag {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  color: var(--teal-soft);
}

.methodology-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 18px;
}

.method-card {
  padding: 26px;
}

.method-icon {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--teal-soft);
  background: linear-gradient(135deg, rgba(45, 212, 191, 0.14), rgba(167, 139, 250, 0.14));
  border: 1px solid var(--border-glass-strong);
  margin-bottom: 14px;
}

.method-card h3 {
  font-size: 1.05rem;
  margin-bottom: 10px;
}

.method-card p {
  font-size: 0.9rem;
}

.disclaimer {
  margin-top: 24px;
  padding: 18px 22px;
}

.disclaimer p {
  font-size: 0.8rem;
}

@media (max-width: 780px) {
  .methodology-grid {
    grid-template-columns: 1fr;
  }
  .bar-row {
    grid-template-columns: 110px 1fr;
  }
}
</style>
