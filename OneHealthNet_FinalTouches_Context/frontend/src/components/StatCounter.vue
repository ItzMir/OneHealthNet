<template>
  <div class="stat">
    <div class="stat-value">
      <span class="gradient-text">{{ display }}</span>{{ suffix }}
    </div>
    <div class="stat-label">{{ label }}</div>
  </div>
</template>

<script setup>
import { onMounted, ref } from "vue";

const props = defineProps({
  target: { type: Number, required: true },
  suffix: { type: String, default: "" },
  label: { type: String, required: true },
  decimals: { type: Number, default: 0 },
  duration: { type: Number, default: 1400 },
});

const display = ref((0).toFixed(props.decimals));

onMounted(() => {
  const start = performance.now();
  function step(now) {
    const t = Math.min(1, (now - start) / props.duration);
    const eased = 1 - Math.pow(1 - t, 3);
    display.value = (props.target * eased).toFixed(props.decimals);
    if (t < 1) requestAnimationFrame(step);
  }
  requestAnimationFrame(step);
});
</script>

<style scoped>
.stat-value {
  font-family: var(--font-display);
  font-size: 2.4rem;
  font-weight: 800;
  color: var(--text-primary);
}

.stat-label {
  font-size: 0.86rem;
  color: var(--text-muted);
  margin-top: 4px;
}
</style>
