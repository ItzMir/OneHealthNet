<template>
  <div class="recs section">
    <div class="container">
      <div class="section-head">
        <span class="eyebrow">Recommendations</span>
        <h1>Lifestyle guidance across <span class="gradient-text-animated">all seven conditions</span></h1>
        <p class="section-sub">
          Filter by category to see the actions that move the needle most, pulled from
          guidance across diabetes, heart, kidney, liver, and metabolic health.
        </p>
      </div>

      <div class="quick-wins">
        <div class="quick-card glass-panel glass-panel--hover">
          <span class="quick-num">01</span>
          <h3>Move your waistline first</h3>
          <p>Waist circumference shows up as a top factor across four of the seven conditions — it's the single highest-leverage number to track.</p>
        </div>
        <div class="quick-card glass-panel glass-panel--hover">
          <span class="quick-num">02</span>
          <h3>Recheck labs together</h3>
          <p>Glucose, lipids, and liver enzymes tend to move together — a combined panel every 6-12 months tells a more complete story than any one test alone.</p>
        </div>
        <div class="quick-card glass-panel glass-panel--hover">
          <span class="quick-num">03</span>
          <h3>Small, sustained changes compound</h3>
          <p>A 5-7% weight change or 150 minutes of weekly activity shows up as meaningfully protective across nearly every condition here.</p>
        </div>
      </div>

      <div class="filter-row">
        <button
          v-for="cat in categories"
          :key="cat"
          class="filter-chip"
          :class="{ active: activeCategory === cat }"
          @click="activeCategory = cat"
        >
          {{ cat }}
        </button>
      </div>

      <div class="rec-grid">
        <div v-for="item in filteredItems" :key="item.disease + item.text" class="rec-card glass-panel glass-panel--hover">
          <div class="rec-card-top">
            <span class="rec-tag">{{ item.category }}</span>
            <span class="rec-disease">{{ item.diseaseName }}</span>
          </div>
          <p>{{ item.text }}</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from "vue";

import { fetchDiseases } from "../api/client";

const diseases = ref([]);
const activeCategory = ref("All");

onMounted(async () => {
  diseases.value = await fetchDiseases();
});

const allItems = computed(() =>
  diseases.value.flatMap((d) =>
    d.recommendations.map((r) => ({ ...r, disease: d.id, diseaseName: d.name }))
  )
);

const categories = computed(() => ["All", ...new Set(allItems.value.map((i) => i.category))]);

const filteredItems = computed(() =>
  activeCategory.value === "All" ? allItems.value : allItems.value.filter((i) => i.category === activeCategory.value)
);
</script>

<style scoped>
.section-head {
  max-width: 660px;
  margin-bottom: 32px;
}

.section-head h1 {
  font-size: 2rem;
  margin-top: 10px;
}

.section-sub {
  margin-top: 12px;
}

.quick-wins {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 40px;
}

.quick-card {
  padding: 24px;
}

.quick-num {
  font-family: var(--font-display);
  font-size: 1.4rem;
  font-weight: 700;
  color: transparent;
  -webkit-text-stroke: 1px var(--border-glass-strong);
  display: block;
  margin-bottom: 10px;
}

.quick-card h3 {
  font-size: 1rem;
  margin-bottom: 8px;
}

.quick-card p {
  font-size: 0.86rem;
}

.filter-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 30px;
}

.filter-chip {
  padding: 8px 16px;
  border-radius: 999px;
  border: 1px solid var(--border-glass);
  background: transparent;
  color: var(--text-secondary);
  font-size: 0.84rem;
  transition: all 0.2s ease;
}

.filter-chip.active {
  background: linear-gradient(120deg, var(--teal), var(--blue));
  color: #04141a;
  border-color: transparent;
}

.rec-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

.rec-card {
  padding: 22px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rec-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.rec-tag {
  font-size: 0.68rem;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(45, 212, 191, 0.12);
  color: var(--teal-soft);
  text-transform: uppercase;
}

.rec-disease {
  font-size: 0.76rem;
  color: var(--text-muted);
}

.rec-card p {
  font-size: 0.9rem;
}

@media (max-width: 860px) {
  .rec-grid {
    grid-template-columns: 1fr 1fr;
  }
  .quick-wins {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 560px) {
  .rec-grid {
    grid-template-columns: 1fr;
  }
}
</style>
