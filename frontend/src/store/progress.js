import { defineStore } from "pinia";

import { NEXT_STEPS } from "../assets/nextSteps";

const STORAGE_KEY = "onehealth_progress_v1";
const MAX_HISTORY = 30;

function loadFromStorage() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : { assessmentHistory: [], actionItems: [] };
  } catch {
    return { assessmentHistory: [], actionItems: [] };
  }
}

function saveToStorage(state) {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ assessmentHistory: state.assessmentHistory, actionItems: state.actionItems })
    );
  } catch {
    // storage unavailable (private mode, quota, etc.) — fail silently, in-memory state still works this session
  }
}

let idCounter = 0;
function nextId() {
  idCounter += 1;
  return `action_${Date.now()}_${idCounter}`;
}

// Only diseases at Moderate risk or above get next-step items auto-added —
// no point cluttering the roadmap with tests for a condition that's Low risk.
const AUTO_ADD_LEVELS = new Set(["Moderate", "High", "Very High"]);

export const useProgressStore = defineStore("progress", {
  state: () => ({
    assessmentHistory: [],
    actionItems: [],
    _hydrated: false,
  }),

  getters: {
    latestAssessment: (state) =>
      state.assessmentHistory.length ? state.assessmentHistory[state.assessmentHistory.length - 1] : null,
    previousAssessment: (state) =>
      state.assessmentHistory.length > 1 ? state.assessmentHistory[state.assessmentHistory.length - 2] : null,
    hasHistory: (state) => state.assessmentHistory.length > 0,

    trendFor: (state) => (diseaseId) => {
      const history = state.assessmentHistory;
      if (history.length < 2) return null;
      const latest = history[history.length - 1].results.find((r) => r.disease === diseaseId);
      const previous = history[history.length - 2].results.find((r) => r.disease === diseaseId);
      if (!latest || !previous || latest.risk === null || previous.risk === null) return null;
      const delta = latest.risk - previous.risk;
      return {
        direction: Math.abs(delta) < 0.01 ? "flat" : delta > 0 ? "up" : "down",
        deltaPct: Math.round(Math.abs(delta) * 100),
      };
    },

    actionsByCategory: (state) => {
      const groups = { test: [], doctor: [], medication: [], lifestyle: [] };
      for (const item of state.actionItems) {
        if (groups[item.category]) groups[item.category].push(item);
      }
      return groups;
    },

    completionPct: (state) => {
      if (!state.actionItems.length) return 0;
      const done = state.actionItems.filter((a) => a.done).length;
      return Math.round((done / state.actionItems.length) * 100);
    },
  },

  actions: {
    hydrate() {
      if (this._hydrated) return;
      const loaded = loadFromStorage();
      this.assessmentHistory = loaded.assessmentHistory || [];
      this.actionItems = loaded.actionItems || [];
      this._hydrated = true;
    },

    recordAssessment(results) {
      this.hydrate();
      const entry = { timestamp: new Date().toISOString(), results };
      this.assessmentHistory.push(entry);
      if (this.assessmentHistory.length > MAX_HISTORY) {
        this.assessmentHistory = this.assessmentHistory.slice(-MAX_HISTORY);
      }
      // Auto-populate the roadmap with next steps for anything Moderate+ risk,
      // skipping diseases that already have an (incomplete) item for the same step.
      for (const r of results) {
        if (!AUTO_ADD_LEVELS.has(r.level)) continue;
        this.addNextStepsForDisease(r.disease, { skipIfExists: true });
      }
      saveToStorage(this);
    },

    addNextStepsForDisease(diseaseId, { skipIfExists = false } = {}) {
      this.hydrate();
      const steps = NEXT_STEPS[diseaseId];
      if (!steps) return;

      const alreadyHasAny = this.actionItems.some((a) => a.diseaseId === diseaseId && !a.done);
      if (skipIfExists && alreadyHasAny) return;

      const toAdd = [];
      steps.tests.forEach((text) => toAdd.push({ category: "test", text }));
      toAdd.push({ category: "doctor", text: `Visit: ${steps.doctor.type}`, note: steps.doctor.note });
      steps.medications.forEach((text) => toAdd.push({ category: "medication", text }));
      steps.lifestyle.forEach((text) => toAdd.push({ category: "lifestyle", text }));

      for (const item of toAdd) {
        const exists = this.actionItems.some((a) => a.diseaseId === diseaseId && a.text === item.text);
        if (exists) continue;
        this.actionItems.push({
          id: nextId(),
          diseaseId,
          category: item.category,
          text: item.text,
          note: item.note || null,
          done: false,
          addedAt: new Date().toISOString(),
        });
      }
      saveToStorage(this);
    },

    toggleAction(id) {
      const item = this.actionItems.find((a) => a.id === id);
      if (!item) return;
      item.done = !item.done;
      item.completedAt = item.done ? new Date().toISOString() : null;
      saveToStorage(this);
    },

    removeAction(id) {
      this.actionItems = this.actionItems.filter((a) => a.id !== id);
      saveToStorage(this);
    },

    clearHistory() {
      this.assessmentHistory = [];
      this.actionItems = [];
      saveToStorage(this);
    },
  },
});
