<template>
  <teleport to="body">
    <transition name="fade">
      <div v-if="open" class="panel-backdrop" @click="$emit('close')"></div>
    </transition>
    <transition name="slide">
      <aside v-if="open" class="panel glass-panel" role="dialog" aria-label="Next steps">
        <button class="close-btn" @click="$emit('close')" aria-label="Close">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 6l12 12M18 6L6 18"/></svg>
        </button>

        <span class="eyebrow">Next steps</span>
        <h2>{{ diseaseName }}</h2>

        <section class="panel-section">
          <h3>Suggested tests</h3>
          <ul class="check-list">
            <li v-for="t in steps.tests" :key="t">{{ t }}</li>
          </ul>
        </section>

        <section class="panel-section">
          <h3>Who to see</h3>
          <p class="doctor-type">{{ steps.doctor.type }}</p>
          <p class="doctor-note">{{ steps.doctor.note }}</p>
        </section>

        <section class="panel-section">
          <h3>Medications & monitoring</h3>
          <ul class="check-list">
            <li v-for="m in steps.medications" :key="m">{{ m }}</li>
          </ul>
        </section>

        <section class="panel-section">
          <h3>Lifestyle actions</h3>
          <ul class="check-list">
            <li v-for="l in steps.lifestyle" :key="l">{{ l }}</li>
          </ul>
        </section>

        <button class="btn btn-primary add-btn" @click="addToRoadmap">
          {{ added ? "Added to your roadmap ✓" : "Add these to my roadmap" }}
        </button>
        <router-link to="/progress" class="roadmap-link">View my full roadmap &rarr;</router-link>
      </aside>
    </transition>
  </teleport>
</template>

<script setup>
import { ref, watch } from "vue";

import { NEXT_STEPS } from "../assets/nextSteps";
import { useProgressStore } from "../store/progress";

const props = defineProps({
  open: { type: Boolean, default: false },
  diseaseId: { type: String, required: true },
  diseaseName: { type: String, required: true },
});
defineEmits(["close"]);

const progressStore = useProgressStore();
const steps = NEXT_STEPS[props.diseaseId] || { tests: [], doctor: { type: "", note: "" }, medications: [], lifestyle: [] };
const added = ref(false);

watch(() => props.open, (val) => {
  if (val) added.value = false;
});

function addToRoadmap() {
  progressStore.addNextStepsForDisease(props.diseaseId);
  added.value = true;
}
</script>

<style scoped>
.panel-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(4, 8, 14, 0.6);
  backdrop-filter: blur(2px);
  z-index: 90;
}

.panel {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: min(420px, 92vw);
  z-index: 91;
  border-radius: 0;
  border-left: 1px solid var(--border-glass-strong);
  overflow-y: auto;
  padding: 32px 28px 40px;
}

.close-btn {
  position: absolute;
  top: 20px;
  right: 20px;
  background: none;
  border: none;
  color: var(--text-muted);
  padding: 6px;
}

.close-btn:hover {
  color: var(--text-primary);
}

.panel h2 {
  font-size: 1.4rem;
  margin-top: 8px;
  margin-bottom: 26px;
}

.panel-section {
  margin-bottom: 24px;
}

.panel-section h3 {
  font-size: 0.86rem;
  color: var(--teal-soft);
  text-transform: uppercase;
  letter-spacing: 0.03em;
  margin-bottom: 12px;
}

.check-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.check-list li {
  font-size: 0.88rem;
  color: var(--text-secondary);
  padding-left: 18px;
  position: relative;
  line-height: 1.5;
}

.check-list li::before {
  content: "";
  position: absolute;
  left: 0;
  top: 8px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--teal-soft);
}

.doctor-type {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 0.94rem;
}

.doctor-note {
  margin-top: 6px;
  font-size: 0.85rem;
}

.add-btn {
  width: 100%;
  margin-top: 8px;
}

.roadmap-link {
  display: block;
  text-align: center;
  margin-top: 14px;
  font-size: 0.82rem;
  color: var(--text-muted);
}

.roadmap-link:hover {
  color: var(--teal-soft);
}

.fade-enter-active, .fade-leave-active {
  transition: opacity 0.25s ease;
}
.fade-enter-from, .fade-leave-to {
  opacity: 0;
}

.slide-enter-active, .slide-leave-active {
  transition: transform 0.32s cubic-bezier(0.22, 1, 0.36, 1);
}
.slide-enter-from, .slide-leave-to {
  transform: translateX(100%);
}
</style>
