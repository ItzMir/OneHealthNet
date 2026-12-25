<template>
  <router-link :to="`/disease/${disease.id}`" class="disease-card glass-panel glass-panel--hover">
    <div class="card-top">
      <span class="guideline">{{ disease.guideline }}</span>
    </div>
    <h3>{{ disease.name }}</h3>
    <p>{{ disease.short_description }}</p>
    <span class="card-link">View details &rarr;</span>
  </router-link>
</template>

<script setup>
defineProps({
  disease: { type: Object, required: true },
});
</script>

<style scoped>
.disease-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 26px;
  height: 100%;
}

.card-top {
  display: flex;
  justify-content: space-between;
}

.guideline {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  color: var(--teal-soft);
  border: 1px solid var(--border-glass-strong);
  padding: 3px 9px;
  border-radius: 999px;
}

h3 {
  font-size: 1.08rem;
}

p {
  font-size: 0.88rem;
  flex: 1;
}

.card-link {
  font-size: 0.84rem;
  color: var(--teal-soft);
  font-weight: 500;
}
</style>
