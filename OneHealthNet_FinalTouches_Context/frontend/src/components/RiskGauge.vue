<template>
  <div class="gauge" :style="{ width: size + 'px', height: size + 'px' }">
    <svg :viewBox="`0 0 ${vb} ${vb}`" :width="size" :height="size">
      <circle
        :cx="vb / 2"
        :cy="vb / 2"
        :r="radius"
        fill="none"
        :stroke="trackColor"
        :stroke-width="strokeWidth"
      />
      <circle
        :cx="vb / 2"
        :cy="vb / 2"
        :r="radius"
        fill="none"
        :stroke="color"
        :stroke-width="strokeWidth"
        stroke-linecap="round"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="dashOffset"
        :transform="`rotate(-90 ${vb / 2} ${vb / 2})`"
        class="gauge-arc"
      />
    </svg>
    <div class="gauge-label">
      <span class="gauge-value" :style="{ color }">{{ displayPct }}%</span>
      <span class="gauge-sub">{{ level }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue";

const props = defineProps({
  risk: { type: Number, required: true }, // 0..1
  level: { type: String, default: "" },
  size: { type: Number, default: 148 },
  strokeWidth: { type: Number, default: 10 },
});

const vb = 200;
const radius = (vb - props.strokeWidth * 2) / 2;
const circumference = 2 * Math.PI * radius;

const animatedRisk = ref(0);

const colorMap = {
  Low: "var(--risk-low)",
  Moderate: "var(--risk-moderate)",
  High: "var(--risk-high)",
  "Very High": "var(--risk-veryhigh)",
};
const color = computed(() => colorMap[props.level] || "var(--teal)");
const trackColor = "rgba(148,178,220,0.14)";

const dashOffset = computed(() => circumference * (1 - animatedRisk.value));
const displayPct = computed(() => Math.round(animatedRisk.value * 100));

function animateTo(target) {
  const start = animatedRisk.value;
  const duration = 900;
  const startTime = performance.now();
  function step(now) {
    const t = Math.min(1, (now - startTime) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    animatedRisk.value = start + (target - start) * eased;
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
}

onMounted(() => animateTo(props.risk));
watch(() => props.risk, (val) => animateTo(val));
</script>

<style scoped>
.gauge {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.gauge-arc {
  transition: stroke 0.3s ease;
}

.gauge-label {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.gauge-value {
  font-family: var(--font-display);
  font-weight: 700;
  font-size: 1.5rem;
}

.gauge-sub {
  font-size: 0.72rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
</style>
