import { defineStore } from "pinia";

import { predictRisks } from "../api/client";
import { useProgressStore } from "./progress";

export const useAssessmentStore = defineStore("assessment", {
  state: () => ({
    formData: {},
    results: null,
    imputedFields: [],
    workflowTrace: null,
    loading: false,
    error: null,
    lastSubmittedAt: null,
  }),
  getters: {
    hasResults: (state) => Array.isArray(state.results) && state.results.length > 0,
    sortedResults: (state) =>
      state.hasResults
        ? [...state.results].sort((a, b) => (b.risk ?? -1) - (a.risk ?? -1))
        : [],
    resultFor: (state) => (diseaseId) =>
      state.results?.find((r) => r.disease === diseaseId) || null,
  },
  actions: {
    updateField(field, value) {
      this.formData[field] = value === "" ? null : value;
    },
    async submitAssessment() {
      this.loading = true;
      this.error = null;
      try {
        const data = await predictRisks(this.formData);
        this.results = data.results;
        this.imputedFields = data.imputed_fields || [];
        this.workflowTrace = data.workflow_trace || null;
        this.lastSubmittedAt = new Date().toISOString();

        // Log this real submission into the progress/history store exactly
        // once per submit — not on every visit to the results page.
        const progressStore = useProgressStore();
        progressStore.hydrate();
        progressStore.recordAssessment(data.results);

        return true;
      } catch (err) {
        this.error = err.message || "Something went wrong while analyzing your data.";
        return false;
      } finally {
        this.loading = false;
      }
    },
    reset() {
      this.formData = {};
      this.results = null;
      this.imputedFields = [];
      this.workflowTrace = null;
      this.error = null;
    },
  },
});
