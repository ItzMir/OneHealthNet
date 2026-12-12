<template>
  <span v-if="!trend" class="trend-arrow trend-arrow--none" title="Not enough history yet">—</span>
  <span v-else class="trend-arrow" :class="`trend-arrow--${trend.direction}`" :title="label">
    <svg v-if="trend.direction === 'down'" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 5v14M6 13l6 6 6-6"/></svg>
    <svg v-else-if="trend.direction === 'up'" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 19V5M6 11l6-6 6 6"/></svg>
    <svg v-else viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M5 12h14"/></svg>
    <span v-if="trend.deltaPct" class="delta">{{ trend.deltaPct }}%</span>
  </span>
</template>

<script setup>
import { computed } from "vue";

const props = defineProps({
  trend: { type: Object, default: null }, // { direction: 'up'|'down'|'flat', deltaPct: number }
});

const label = computed(() => {
  if (!props.trend) return "";
  if (props.trend.direction === "down") return `Improved ${props.trend.deltaPct}% since last assessment`;
  if (props.trend.direction === "up") return `Worsened ${props.trend.deltaPct}% since last assessment`;
  return "No meaningful change since last assessment";
});
</script>

<style scoped>
.trend-arrow {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  font-size: 0.72rem;
  font-family: var(--font-mono);
}

.trend-arrow--down {
  color: var(--risk-low);
}

.trend-arrow--up {
  color: var(--risk-veryhigh);
}

.trend-arrow--flat {
  color: var(--text-muted);
}

.trend-arrow--none {
  color: var(--text-muted);
  font-family: var(--font-body);
}
</style>
