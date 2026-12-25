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

      <DocumentUpload v-if="currentStep === 0" :current-values="store.formData" @applied="onDocumentApplied" />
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

        <section v-if="isLastStep" class="history-section">
          <h3>Health history and current concerns</h3>
          <p class="history-intro">These questions add context to your screening record. Choose “Not provided / unsure” when you do not know. Your answers are not used to diagnose a condition.</p>

          <label class="block-label" for="chief-concern">What would you most like to discuss with a healthcare professional? <span class="hint">· optional</span></label>
          <textarea id="chief-concern" v-model="store.chiefConcern" maxlength="2000" rows="3"
            placeholder="Briefly describe your main concern. Avoid including names or contact information." />

          <div class="history-group">
            <h4>Medical history</h4>
            <p class="hint">Have you ever been told by a healthcare professional that you have any of these conditions?</p>
            <div class="history-grid">
              <label v-for="field in medicalHistoryFields" :key="field.key" class="history-field">
                <span>{{ field.label }}</span>
                <select v-model="store.medicalHistory[field.key]">
                  <option :value="null">Not provided / unsure</option>
                  <option :value="true">Yes</option>
                  <option :value="false">No</option>
                </select>
              </label>
            </div>
          </div>

          <div class="history-group">
            <h4>Symptoms</h4>
            <p class="hint">Are you currently experiencing or have you recently experienced any of these?</p>
            <div class="history-grid">
              <label v-for="field in symptomFields" :key="field.key" class="history-field">
                <span>{{ field.label }}</span>
                <select v-model="store.symptoms[field.key]">
                  <option :value="null">Not provided / unsure</option>
                  <option :value="true">Yes</option>
                  <option :value="false">No</option>
                </select>
              </label>
            </div>
          </div>

          <div class="history-group">
            <h4>Family history</h4>
            <p class="hint">Has a close family member (such as a parent or sibling) had any of these conditions?</p>
            <div class="history-grid">
              <label v-for="field in familyHistoryFields" :key="field.key" class="history-field">
                <span>{{ field.label }}</span>
                <select v-model="store.familyHistory[field.key]">
                  <option :value="null">Not provided / unsure</option>
                  <option :value="true">Yes</option>
                  <option :value="false">No</option>
                </select>
              </label>
            </div>
            <p class="hint">Family history of diabetes is already collected in the Lifestyle section above.</p>
          </div>

          <div class="history-group">
            <h4>Medication history</h4>
            <p class="hint">Medication history is stored as patient-reported information. Medication names are not treated as proof of a diagnosis.</p>
            <label class="block-label" for="medication-status">Which best describes your medication history?</label>
            <select id="medication-status" :value="store.medicationHistoryStatus" @change="onMedicationStatusChange">
              <option value="not_provided">Not provided / unsure</option>
              <option value="none_reported">I have no medication to report</option>
              <option value="reported">I take or have previously taken medication</option>
            </select>

            <div v-if="store.medicationHistoryStatus === 'reported'" class="medication-entry">
              <div class="field-grid">
                <div class="field">
                  <label for="medication-name">Medication name</label>
                  <input id="medication-name" v-model="medicationDraft.medication_name" maxlength="200" placeholder="Name on the package or prescription" />
                </div>
                <div class="field">
                  <label for="medication-entry-status">Status</label>
                  <select id="medication-entry-status" v-model="medicationDraft.status" @change="onMedicationEntryStatusChange">
                    <option value="current">Currently taking</option>
                    <option value="discontinued">Discontinued</option>
                    <option value="historical">Historical / not sure whether current</option>
                  </select>
                </div>
                <div class="field">
                  <label for="medication-strength">Strength <span class="hint">· optional</span></label>
                  <input id="medication-strength" v-model="medicationDraft.strength" maxlength="80" placeholder="e.g. strength on package" />
                </div>
                <div class="field">
                  <label for="medication-dose">Dose <span class="hint">· optional</span></label>
                  <input id="medication-dose" v-model="medicationDraft.dose" maxlength="80" placeholder="As written on prescription" />
                </div>
                <div class="field">
                  <label for="medication-frequency">Frequency <span class="hint">· optional</span></label>
                  <input id="medication-frequency" v-model="medicationDraft.frequency" maxlength="120" placeholder="As written on prescription" />
                </div>
                <div class="field">
                  <label for="medication-route">Route <span class="hint">· optional</span></label>
                  <input id="medication-route" v-model="medicationDraft.route" maxlength="40" placeholder="e.g. oral" />
                </div>
                <div class="field">
                  <label for="medication-started">Start date <span class="hint">· optional</span></label>
                  <input id="medication-started" v-model="medicationDraft.started_on" type="date" />
                </div>
                <div class="field">
                  <label for="medication-ended">End date <span class="hint">· optional</span></label>
                  <input id="medication-ended" v-model="medicationDraft.ended_on" type="date" :disabled="medicationDraft.status === 'current'" />
                </div>
              </div>
              <p v-if="medicationError" class="hint warning">{{ medicationError }}</p>
              <button type="button" class="btn btn-ghost add-medication" @click="addMedication">Add medication</button>
              <ul v-if="store.medicationHistory.length" class="medication-list">
                <li v-for="(item, index) in store.medicationHistory" :key="index">
                  <span><strong>{{ item.medication_name }}</strong> · {{ medicationStatusLabel(item.status) }}<small>{{ [item.strength, item.dose, item.frequency].filter(Boolean).join(' · ') }}</small></span>
                  <button type="button" class="remove-medication" @click="store.removeMedication(index)">Remove</button>
                </li>
              </ul>
            </div>
          </div>
        </section>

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
const medicationError = ref("");
const medicationDraft = reactive({
  medication_name: "", status: "current", strength: "", dose: "",
  route: "", frequency: "", started_on: "", ended_on: "",
});

const medicalHistoryFields = [
  { key: "diabetes", label: "Diabetes" },
  { key: "hypertension", label: "High blood pressure (hypertension)" },
  { key: "ckd", label: "Chronic kidney disease" },
  { key: "dyslipidemia", label: "High cholesterol / dyslipidemia" },
  { key: "cvd", label: "Cardiovascular disease" },
  { key: "metabolic_syndrome", label: "Metabolic syndrome" },
  { key: "liver_disease", label: "Liver disease" },
];
const symptomFields = [
  { key: "polyuria", label: "Frequent urination" },
  { key: "polydipsia", label: "Increased thirst" },
  { key: "unintentional_weight_loss", label: "Unintentional weight loss" },
  { key: "fatigue", label: "Fatigue" },
  { key: "blurred_vision", label: "Blurred vision" },
  { key: "headache", label: "Headache" },
  { key: "chest_pain", label: "Chest pain" },
  { key: "shortness_of_breath", label: "Shortness of breath" },
  { key: "leg_swelling", label: "Leg swelling" },
  { key: "reduced_urine_output", label: "Reduced urine output" },
];
const familyHistoryFields = [
  { key: "heart_disease", label: "Heart disease" },
  { key: "kidney_disease", label: "Kidney disease" },
  { key: "stroke", label: "Stroke" },
];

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
function onMedicationStatusChange(event) {
  store.setMedicationHistoryStatus(event.target.value);
  medicationError.value = "";
}
function onMedicationEntryStatusChange() {
  if (medicationDraft.status === "current") medicationDraft.ended_on = "";
}
function addMedication() {
  medicationError.value = "";
  if (medicationDraft.started_on && medicationDraft.ended_on
      && medicationDraft.ended_on < medicationDraft.started_on) {
    medicationError.value = "End date cannot be earlier than start date.";
    return;
  }
  try {
    store.addMedication(medicationDraft);
    Object.assign(medicationDraft, {
      medication_name: "", status: "current", strength: "", dose: "",
      route: "", frequency: "", started_on: "", ended_on: "",
    });
  } catch (error) {
    medicationError.value = error.message || "Could not add this medication.";
  }
}
function medicationStatusLabel(status) {
  return ({ current: "Current", discontinued: "Discontinued", historical: "Historical" })[status] || "Status unknown";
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
.assessment-inner{max-width:820px}.progress-row{margin-bottom:18px}.progress-track{margin-top:10px;height:4px;border-radius:4px;background:rgba(148,178,220,.14);overflow:hidden}.progress-fill{height:100%;background:linear-gradient(90deg,var(--teal),var(--blue),var(--violet));transition:width .35s ease}.steps-nav{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:22px}.step-pill{padding:7px 14px;border-radius:999px;border:1px solid var(--border-glass);background:transparent;color:var(--text-muted);font-size:.8rem}.step-pill.done{color:var(--teal-soft);border-color:var(--border-glass-strong)}.step-pill.active{color:#04141a;background:linear-gradient(120deg,var(--teal),var(--blue));border-color:transparent}.applied-note{margin-bottom:18px;padding:10px 16px;border-radius:var(--radius-sm);background:rgba(45,212,191,.08);color:var(--teal-soft);font-size:.83rem}.form-panel{padding:34px}.step-desc{margin:8px 0 26px;font-size:.9rem}.field-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:18px 20px}.warning{color:var(--risk-moderate)}.consent-panel{margin-top:28px;padding:18px;border:1px solid var(--border-glass-strong);border-radius:var(--radius-md);background:rgba(45,212,191,.04)}.consent-panel h3{font-size:1rem;margin-bottom:8px}.consent-panel p{font-size:.84rem;line-height:1.65;color:var(--text-secondary)}.consent-check{display:flex;align-items:flex-start;gap:10px;margin-top:14px;font-size:.84rem;line-height:1.55;color:var(--text-primary)}.consent-check input{width:auto;min-width:17px;margin-top:3px;accent-color:var(--teal)}.form-actions{margin-top:30px;display:flex;justify-content:space-between;gap:12px}.error-text{margin-top:14px;color:var(--risk-veryhigh);font-size:.86rem}
.history-section{margin-top:30px;padding-top:24px;border-top:1px solid var(--border-glass)}.history-section h3{font-size:1.1rem}.history-intro{font-size:.82rem;line-height:1.6;color:var(--text-secondary);margin:8px 0 20px}.block-label{display:block;font-size:.84rem;font-weight:600;margin:14px 0 8px}.history-group{margin-top:24px}.history-group h4{font-size:.92rem;margin-bottom:5px}.history-group>.hint{display:block;margin-bottom:12px}.history-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.history-field{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:10px 12px;border:1px solid var(--border-glass);border-radius:10px;font-size:.82rem}.history-field span{line-height:1.4}.history-field select{width:min(180px,48%);min-width:130px}.medication-entry{margin-top:14px;padding:16px;border:1px solid var(--border-glass);border-radius:12px}.add-medication{margin-top:12px}.medication-list{list-style:none;padding:0;margin:14px 0 0}.medication-list li{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:10px 0;border-bottom:1px solid var(--border-glass);font-size:.82rem}.medication-list small{display:block;color:var(--text-muted);margin-top:4px}.remove-medication{border:0;background:none;color:var(--risk-moderate);font-size:.78rem;cursor:pointer;white-space:nowrap}
@media(max-width:620px){.field-grid,.history-grid{grid-template-columns:1fr}.form-panel{padding:22px}.history-field{align-items:flex-start;flex-direction:column}.history-field select{width:100%}}
</style>
