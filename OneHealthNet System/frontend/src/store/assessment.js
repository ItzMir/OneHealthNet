import { defineStore } from "pinia";
import { createAssessment, fetchAssessment, fetchAssessmentHistory } from "../api/client";
import { useAuthStore } from "./auth";
import { useProgressStore } from "./progress";

function emptyStructuredHistory() {
  return {
    chiefConcern: "",
    symptoms: {
      polyuria: null, polydipsia: null, unintentional_weight_loss: null,
      fatigue: null, blurred_vision: null, headache: null, chest_pain: null,
      shortness_of_breath: null, leg_swelling: null, reduced_urine_output: null,
    },
    medicalHistory: {
      diabetes: null, hypertension: null, ckd: null, dyslipidemia: null,
      cvd: null, metabolic_syndrome: null, liver_disease: null,
    },
    familyHistory: {
      diabetes: null, heart_disease: null, kidney_disease: null, stroke: null,
    },
    medicationHistoryStatus: "not_provided",
    medicationHistory: [],
  };
}

export const useAssessmentStore = defineStore("assessment", {
  state: () => ({
    formData: {},
    ...emptyStructuredHistory(),
    results: null,
    assessmentId: null,
    assessmentCreatedAt: null,
    imputedFields: [],
    workflowTrace: null,
    loading: false,
    loadingSaved: false,
    error: null,
    lastSubmittedAt: null,
  }),
  getters: {
    hasResults: (state) => Array.isArray(state.results) && state.results.length > 0,
    sortedResults: (state) => state.hasResults ? [...state.results].sort((a, b) => (b.risk ?? -1) - (a.risk ?? -1)) : [],
    resultFor: (state) => (diseaseId) => state.results?.find((result) => result.disease === diseaseId) || null,
  },
  actions: {
    updateField(field, value) { this.formData[field] = value === "" ? null : value; },

    setMedicationHistoryStatus(status) {
      this.medicationHistoryStatus = status;
      if (status !== "reported") this.medicationHistory = [];
    },

    addMedication(entry) {
      const name = String(entry?.medication_name || "").trim();
      if (!name) throw new Error("Enter a medication name before adding it.");
      this.medicationHistory.push({
        medication_name: name,
        status: entry.status || "current",
        strength: entry.strength || null,
        dose: entry.dose || null,
        route: entry.route || null,
        frequency: entry.frequency || null,
        started_on: entry.started_on || null,
        ended_on: entry.ended_on || null,
      });
      this.medicationHistoryStatus = "reported";
    },

    removeMedication(index) {
      if (index < 0 || index >= this.medicationHistory.length) return;
      this.medicationHistory.splice(index, 1);
      if (!this.medicationHistory.length) this.medicationHistoryStatus = "not_provided";
    },

    applySavedAssessment(data) {
      this.assessmentId = data.id || data.assessment?.id || null;
      this.assessmentCreatedAt = data.created_at || data.assessment?.created_at || null;
      this.results = Array.isArray(data.results) ? data.results : [];
      this.imputedFields = data.completeness?.imputed_fields_reported_by_model || data.imputed_fields || [];
      this.workflowTrace = data.workflow_trace || null;
      this.lastSubmittedAt = this.assessmentCreatedAt || new Date().toISOString();
      if (data.input_snapshot && typeof data.input_snapshot === "object") this.formData = { ...data.input_snapshot };

      const defaults = emptyStructuredHistory();
      this.chiefConcern = data.chief_concern ?? defaults.chiefConcern;
      this.symptoms = { ...defaults.symptoms, ...(data.symptoms || {}) };
      this.medicalHistory = { ...defaults.medicalHistory, ...(data.medical_history || {}) };
      this.familyHistory = { ...defaults.familyHistory, ...(data.family_history || {}) };

      // Older assessment rows stored medication_history_json as a plain list.
      const storedMedication = data.medication_history;
      if (Array.isArray(storedMedication)) {
        this.medicationHistory = storedMedication;
        this.medicationHistoryStatus = storedMedication.length ? "reported" : (data.medication_history_status || "not_provided");
      } else {
        this.medicationHistory = [];
        this.medicationHistoryStatus = data.medication_history_status || "not_provided";
      }
    },

    async loadAssessment(assessmentId) {
      this.loadingSaved = true;
      try {
        const data = await fetchAssessment(assessmentId);
        this.applySavedAssessment(data);
        return true;
      } catch (error) {
        this.error = error?.response?.data?.detail || error.message || "Could not load the saved assessment.";
        return false;
      } finally { this.loadingSaved = false; }
    },

    async loadLatestAssessment() {
      if (this.hasResults || this.loadingSaved) return this.hasResults;
      this.loadingSaved = true;
      try {
        const history = await fetchAssessmentHistory(1);
        const latest = history.items?.[0];
        if (!latest) return false;
        const data = await fetchAssessment(latest.id);
        this.applySavedAssessment(data);
        return true;
      } catch (error) {
        this.error = error?.response?.data?.detail || error.message || "Could not load your latest saved assessment.";
        return false;
      } finally { this.loadingSaved = false; }
    },

    async submitAssessment(consentAccepted) {
      if (!consentAccepted) {
        this.error = "Please read and accept the consent notice before continuing.";
        return false;
      }
      if (this.medicationHistoryStatus === "reported" && !this.medicationHistory.length) {
        this.error = "Add at least one medication or choose another medication-history option.";
        return false;
      }
      this.loading = true;
      this.error = null;
      try {
        const response = await createAssessment({
          health_data: this.formData,
          chief_concern: this.chiefConcern || null,
          symptoms: this.symptoms,
          medical_history: this.medicalHistory,
          family_history: this.familyHistory,
          medication_history_status: this.medicationHistoryStatus,
          medication_history: this.medicationHistory,
          consent_accepted: true,
          consent_version: "screening-data-v1",
        });
        this.applySavedAssessment(response);
        this.workflowTrace = response.workflow_trace || null;
        const userId = useAuthStore().user?.id;
        if (userId) await useProgressStore().loadServerHistory(userId);
        return true;
      } catch (error) {
        this.error = error?.response?.data?.detail || error.message || "The assessment could not be saved.";
        return false;
      } finally { this.loading = false; }
    },

    reset() {
      this.formData = {};
      Object.assign(this, emptyStructuredHistory());
      this.results = null;
      this.assessmentId = null;
      this.assessmentCreatedAt = null;
      this.imputedFields = [];
      this.workflowTrace = null;
      this.error = null;
      this.lastSubmittedAt = null;
    },
  },
});
