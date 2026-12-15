<template>
  <div class="assessment section">
    <div class="container assessment-inner">
      <div class="progress-row">
        <span class="eyebrow">Step {{ currentStep + 1 }} of {{ FORM_STEPS.length }}</span>
        <div class="progress-track"><div class="progress-fill" :style="{ width: progressPct + '%' }" /></div>
      </div>
      <div class="steps-nav">
        <button v-for="(step, i) in FORM_STEPS" :key="step.key" class="step-pill"
          :class="{ active: i === currentStep, done: i < currentStep }" @click="goTo(i)">{{ step.title }}</button>
      </div>

      <DocumentUpload v-if="currentStep === 0" @applied="onDocumentApplied" />
      <p v-if="appliedCount" class="applied-note">Applied {{ appliedCount }} value{{ appliedCount === 1 ? "" : "s" }} from your document. Review the values before submission.</p>

      <div class="glass-panel form-panel">
        <h2>{{ currentStepData.title }}</h2>
        <p class="step-desc">{{ currentStepData.description }}</p>
        <div class="field-grid">
          <div v-for="field in currentStepData.fields" :key="field.key" class="field">
            <label :for="field.key">{{ field.label }} <span v-if="field.unit" class="hint">({{ field.unit }})</span><span v-if="field.optional" class="hint"> · optional</span></label>
            <select v-if="field.type === 'select'" :id="field.key" :value="store.formData[field.key] ?? ''" @change="onInput(field, $event.target.value)">
              <option value="">Not provided</option>
              <option v-for="opt in field.options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </select>
            <input v-else :id="field.key" type="number" inputmode="decimal" :min="field.range?.[0]" :max="field.range?.[1]"
              :placeholder="field.placeholder || 'Leave blank if unknown'" :value="store.formData[field.key] ?? ''" @input="onInput(field, $event.target.value)" />
            <span v-if="warnings[field.key]" class="hint warning">{{ warnings[field.key] }}</span>
          </div>
        </div>

        <div v-if="isLastStep" class="consent-panel">
          <h3>Consent to save and analyze this assessment</h3>
          <p>OneHealthNet will save the information you enter, the screening estimates, and model explanations to your authenticated patient record. This information is used to calculate screening estimates and retrieve relevant clinician-approved guidance. The estimates are not diagnoses. Your information is not sent to Gemini by this assessment workflow.</p>
          <label class="consent-check">
            <input v-model="consentAccepted" type="checkbox" />
            <span>I have read this notice and agree to the collection and use of this information for the purposes described above. I understand that I can ask the care team about my records and applicable retention policy.</span>
          </label>
        </div>

        <div class="form-actions">
          <button class="btn btn-ghost" :disabled="currentStep === 0 || store.loading" @click="prev">Back</button>
          <button v-if="!isLastStep" class="btn btn-primary" @click="next">Continue</button>
          <button v-else class="btn btn-primary" :disabled="store.loading || !consentAccepted" @click="submit">{{ store.loading ? "Saving and analyzing…" : "Agree & analyze" }}</button>
        </div>
        <p v-if="store.error" class="error-text" role="alert">{{ store.error }}</p>
      </div>
    </div>

    <ModelWorkflowModal :open="workflowOpen" :loading="store.loading" :trace="store.workflowTrace" :results="store.results || []"
      :error="store.error || ''" @close="workflowOpen = false" @continue="continueToResults" />
  </div>
</template>

<script setup>
import { computed, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { FORM_STEPS } from "../assets/formFields";
import DocumentUpload from "../components/DocumentUpload.vue";
import ModelWorkflowModal from "../components/ModelWorkflowModal.vue";
import { useAssessmentStore } from "../store/assessment";

const store = useAssessmentStore();
const router = useRouter();
const currentStep = ref(0);
const warnings = reactive({});
const appliedCount = ref(0);
const workflowOpen = ref(false);
const consentAccepted = ref(false);

function onDocumentApplied(values) {
  Object.entries(values).forEach(([key, value]) => store.updateField(key, value));
  appliedCount.value = Object.keys(values).length;
}
const currentStepData = computed(() => FORM_STEPS[currentStep.value]);
const isLastStep = computed(() => currentStep.value === FORM_STEPS.length - 1);
const progressPct = computed(() => ((currentStep.value + 1) / FORM_STEPS.length) * 100);
function onInput(field, rawValue) {
  const value = rawValue === "" ? null : Number(rawValue);
  store.updateField(field.key, value);
  if (value !== null && field.range) {
    const [min, max] = field.range;
    warnings[field.key] = value < min || value > max ? `Typical reference range is ${min}–${max} ${field.unit || ""}. Check your entry.` : "";
  } else warnings[field.key] = "";
}
function goTo(index) { if (!store.loading) currentStep.value = index; }
function next() { if (currentStep.value < FORM_STEPS.length - 1) currentStep.value += 1; }
function prev() { if (currentStep.value > 0) currentStep.value -= 1; }
async function submit() {
  workflowOpen.value = true;
  await store.submitAssessment(consentAccepted.value);
}
function continueToResults() {
  if (!store.hasResults || store.loading) return;
  workflowOpen.value = false;
  router.push("/results");
}
</script>

<style scoped>
.assessment-inner{max-width:820px}.progress-row{margin-bottom:18px}.progress-track{margin-top:10px;height:4px;border-radius:4px;background:rgba(148,178,220,.14);overflow:hidden}.progress-fill{height:100%;background:linear-gradient(90deg,var(--teal),var(--blue),var(--violet));transition:width .35s ease}.steps-nav{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:22px}.step-pill{padding:7px 14px;border-radius:999px;border:1px solid var(--border-glass);background:transparent;color:var(--text-muted);font-size:.8rem}.step-pill.done{color:var(--teal-soft);border-color:var(--border-glass-strong)}.step-pill.active{color:#04141a;background:linear-gradient(120deg,var(--teal),var(--blue));border-color:transparent}.applied-note{margin-bottom:18px;padding:10px 16px;border-radius:var(--radius-sm);background:rgba(45,212,191,.08);color:var(--teal-soft);font-size:.83rem}.form-panel{padding:34px}.step-desc{margin:8px 0 26px;font-size:.9rem}.field-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:18px 20px}.warning{color:var(--risk-moderate)}.consent-panel{margin-top:28px;padding:18px;border:1px solid var(--border-glass-strong);border-radius:var(--radius-md);background:rgba(45,212,191,.04)}.consent-panel h3{font-size:1rem;margin-bottom:8px}.consent-panel p{font-size:.84rem;line-height:1.65;color:var(--text-secondary)}.consent-check{display:flex;align-items:flex-start;gap:10px;margin-top:14px;font-size:.84rem;line-height:1.55;color:var(--text-primary)}.consent-check input{width:auto;min-width:17px;margin-top:3px;accent-color:var(--teal)}.form-actions{margin-top:30px;display:flex;justify-content:space-between;gap:12px}.error-text{margin-top:14px;color:var(--risk-veryhigh);font-size:.86rem}@media(max-width:620px){.field-grid{grid-template-columns:1fr}.form-panel{padding:22px}}
</style>
