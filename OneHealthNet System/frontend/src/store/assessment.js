import { defineStore } from "pinia";
import { createAssessment, fetchAssessment, fetchAssessmentHistory } from "../api/client";
import { useAuthStore } from "./auth";
import { useProgressStore } from "./progress";

export const useAssessmentStore = defineStore("assessment", {
  state: () => ({
    formData: {},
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

    applySavedAssessment(data) {
      this.assessmentId = data.id || data.assessment?.id || null;
      this.assessmentCreatedAt = data.created_at || data.assessment?.created_at || null;
      this.results = Array.isArray(data.results) ? data.results : [];
      this.imputedFields = data.completeness?.imputed_fields_reported_by_model || data.imputed_fields || [];
      this.workflowTrace = data.workflow_trace || null;
      this.lastSubmittedAt = this.assessmentCreatedAt || new Date().toISOString();
      if (data.input_snapshot && typeof data.input_snapshot === "object") this.formData = { ...data.input_snapshot };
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
      this.loading = true;
      this.error = null;
      try {
        const response = await createAssessment({
          health_data: this.formData,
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
