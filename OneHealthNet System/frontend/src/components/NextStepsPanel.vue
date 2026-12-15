<template>
  <teleport to="body">
    <transition name="fade"><div v-if="open" class="panel-backdrop" @click="$emit('close')"></div></transition>
    <transition name="slide">
      <aside v-if="open" class="panel glass-panel" role="dialog" aria-modal="true" aria-label="Appointment preparation">
        <button class="close-btn" @click="$emit('close')" aria-label="Close">×</button>
        <span class="eyebrow">Appointment preparation</span>
        <h2>{{ diseaseName }}</h2>
        <p class="intro">Use these prompts to prepare for a conversation with a qualified healthcare professional. They are not personalized medical advice or test orders.</p>

        <section class="panel-section">
          <h3>Information to bring</h3>
          <ul class="check-list"><li v-for="item in steps.preparation" :key="item">{{ item }}</li></ul>
        </section>
        <section class="panel-section">
          <h3>Questions to discuss</h3>
          <ul class="check-list"><li v-for="item in steps.questions" :key="item">{{ item }}</li></ul>
        </section>

        <p class="safety-note">A clinician must decide whether examination, testing, diagnosis, or treatment is appropriate. Do not change prescribed treatment based on this screening result.</p>
        <button class="btn btn-primary add-btn" @click="addToRoadmap">{{ added ? "Added to your roadmap ✓" : "Add these prompts to my roadmap" }}</button>
        <router-link to="/progress" class="roadmap-link">View your progress history →</router-link>
      </aside>
    </transition>
  </teleport>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { NEXT_STEPS } from "../assets/nextSteps";
import { useAuthStore } from "../store/auth";
import { useProgressStore } from "../store/progress";

const props = defineProps({
  open: { type: Boolean, default: false },
  diseaseId: { type: String, required: true },
  diseaseName: { type: String, required: true },
});
defineEmits(["close"]);
const auth = useAuthStore();
const progressStore = useProgressStore();
const authStore = useAuthStore();
const added = ref(false);
const steps = computed(() => NEXT_STEPS[props.diseaseId] || { preparation: [], questions: [] });
watch(() => props.open, (isOpen) => { if (isOpen) added.value = false; });
function addToRoadmap() {
  if (!auth.user?.id) return;
  progressStore.hydrate(auth.user.id);
  progressStore.addNextStepsForDisease(props.diseaseId);
  added.value = true;
}
</script>

<style scoped>
.panel-backdrop{position:fixed;inset:0;background:rgba(4,8,14,.62);backdrop-filter:blur(2px);z-index:90}.panel{position:fixed;top:0;right:0;bottom:0;width:min(440px,94vw);z-index:91;border-radius:0;border-left:1px solid var(--border-glass-strong);overflow-y:auto;padding:34px 28px 40px}.close-btn{position:absolute;top:16px;right:20px;background:none;border:0;color:var(--text-muted);font-size:1.8rem;line-height:1;padding:4px}.panel h2{font-size:1.4rem;margin:8px 36px 12px 0}.intro,.safety-note{font-size:.84rem;line-height:1.6;color:var(--text-secondary)}.panel-section{margin:24px 0}.panel-section h3{font-size:.86rem;color:var(--teal-soft);text-transform:uppercase;letter-spacing:.03em;margin-bottom:12px}.check-list{display:flex;flex-direction:column;gap:10px;padding:0;margin:0;list-style:none}.check-list li{font-size:.88rem;color:var(--text-secondary);padding-left:18px;position:relative;line-height:1.55}.check-list li:before{content:"•";position:absolute;left:0;color:var(--teal-soft);font-weight:700}.safety-note{padding:12px;border:1px solid var(--border-glass);border-radius:10px}.add-btn{width:100%;margin-top:18px}.roadmap-link{display:block;text-align:center;margin-top:14px;font-size:.82rem;color:var(--text-muted)}.roadmap-link:hover{color:var(--teal-soft)}.fade-enter-active,.fade-leave-active{transition:opacity .25s ease}.fade-enter-from,.fade-leave-to{opacity:0}.slide-enter-active,.slide-leave-active{transition:transform .32s cubic-bezier(.22,1,.36,1)}.slide-enter-from,.slide-leave-to{transform:translateX(100%)}
</style>
