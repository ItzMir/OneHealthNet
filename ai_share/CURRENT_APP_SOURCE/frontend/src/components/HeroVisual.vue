<template>
  <div class="hero-visual">
    <svg class="pulse-svg" viewBox="0 0 600 160" preserveAspectRatio="none">
      <defs>
        <linearGradient id="pulseGrad" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stop-color="var(--teal)" />
          <stop offset="55%" stop-color="var(--blue)" />
          <stop offset="100%" stop-color="var(--violet)" />
        </linearGradient>
      </defs>
      <path
        class="pulse-path"
        d="M0,80 L70,80 L95,80 L110,30 L130,140 L150,80 L180,80 L210,80 L230,55 L250,105 L270,80 L600,80"
        fill="none"
        stroke="url(#pulseGrad)"
        stroke-width="2.5"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle class="pulse-dot" r="4.5" fill="var(--teal-soft)">
        <animateMotion
          dur="3.2s"
          repeatCount="indefinite"
          path="M0,80 L70,80 L95,80 L110,30 L130,140 L150,80 L180,80 L210,80 L230,55 L250,105 L270,80 L600,80"
        />
      </circle>
    </svg>

    <template v-if="props.decorative">
      <div class="chip chip-1 glass-panel"><span class="chip-label">Screening context</span><span class="chip-value">Information, not a diagnosis</span></div>
      <div class="chip chip-2 glass-panel"><span class="chip-label">Preparation</span><span class="chip-value">Reports and questions</span></div>
      <div class="chip chip-3 glass-panel"><span class="chip-label">One patient brief</span><span class="chip-value">A clearer conversation</span></div>
    </template>
    <template v-else-if="topTwo.length">
      <div class="chip chip-1 glass-panel">
        <span class="chip-label">{{ topTwo[0].name }}</span>
        <span class="chip-value" :class="levelClass(topTwo[0].level)">
          {{ topTwo[0].level }} · {{ Math.round(topTwo[0].risk * 100) }}%
        </span>
        <TrendArrow v-if="trend0" :trend="trend0" />
      </div>
      <div v-if="topTwo[1]" class="chip chip-2 glass-panel">
        <span class="chip-label">{{ topTwo[1].name }}</span>
        <span class="chip-value" :class="levelClass(topTwo[1].level)">
          {{ topTwo[1].level }} · {{ Math.round(topTwo[1].risk * 100) }}%
        </span>
      </div>
      <div class="chip chip-3 glass-panel">
        <span class="chip-label">Top factor</span>
        <span class="chip-value">{{ topTwo[0].top_factors?.[0] || "—" }}</span>
      </div>
    </template>
    <template v-else>
      <router-link to="/assessment" class="chip chip-cta glass-panel">
        <span class="chip-label">No assessment yet</span>
        <span class="chip-value cta">Take your first one &rarr;</span>
      </router-link>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted } from "vue";

import TrendArrow from "./TrendArrow.vue";
import { useProgressStore } from "../store/progress";

const props = defineProps({ decorative: { type: Boolean, default: false } });
const progressStore = useProgressStore();
if (!props.decorative) onMounted(() => progressStore.hydrate());

const topTwo = computed(() => {
  const results = progressStore.latestAssessment?.results || [];
  return [...results]
    .filter((r) => r.risk !== null)
    .sort((a, b) => b.risk - a.risk)
    .slice(0, 2);
});

const trend0 = computed(() => (topTwo.value[0] ? progressStore.trendFor(topTwo.value[0].disease) : null));

function levelClass(level) {
  return `level-${(level || "").toLowerCase().replace(" ", "-")}`;
}
</script>

<style scoped>
.hero-visual {
  position: relative;
  width: 100%;
  height: 260px;
  margin-top: 20px;
}

.pulse-svg {
  width: 100%;
  height: 160px;
  opacity: 0.9;
  filter: drop-shadow(0 0 14px rgba(45, 212, 191, 0.25));
}

.pulse-path {
  stroke-dasharray: 6 4;
  animation: dash-flow 3s linear infinite;
}

@keyframes dash-flow {
  to {
    stroke-dashoffset: -100;
  }
}

.chip {
  position: absolute;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 16px;
  border-radius: var(--radius-md);
  animation: float-chip 6s ease-in-out infinite;
}

.chip-1 {
  top: 6px;
  right: 6%;
  animation-delay: 0s;
}

.chip-2 {
  bottom: 20px;
  left: 2%;
  animation-delay: 1.2s;
}

.chip-3 {
  bottom: 0;
  right: 22%;
  animation-delay: 2.4s;
}

.chip-cta {
  top: 30px;
  right: 8%;
  text-decoration: none;
  transition: border-color 0.2s ease;
}

.chip-cta:hover {
  border-color: var(--teal-soft);
}

@keyframes float-chip {
  0%,
  100% {
    transform: translateY(0);
  }
  50% {
    transform: translateY(-8px);
  }
}

.chip-label {
  font-size: 0.68rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.chip-value {
  font-family: var(--font-mono);
  font-size: 0.82rem;
  color: var(--text-primary);
  display: flex;
  align-items: center;
  gap: 6px;
}

.chip-value.cta {
  color: var(--teal-soft);
}

.level-low { color: var(--risk-low); }
.level-moderate { color: var(--risk-moderate); }
.level-high { color: var(--risk-high); }
.level-very-high { color: var(--risk-veryhigh); }

@media (prefers-reduced-motion: reduce) { .pulse-path, .chip { animation: none !important; } .pulse-dot { display: none; } }

@media (max-width: 720px) {
  .hero-visual {
    height: 210px;
  }
  .chip {
    padding: 9px 12px;
  }
}
</style>
