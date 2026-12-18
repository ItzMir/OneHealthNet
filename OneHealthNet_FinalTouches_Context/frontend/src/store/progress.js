import { defineStore } from "pinia";
import { fetchAssessmentHistory } from "../api/client";
import { NEXT_STEPS } from "../assets/nextSteps";

const STORAGE_PREFIX = "onehealth_preparation_v3_user_";

function emptyLocalState() { return { actionItems: [] }; }
function parseLocal(raw) {
  if (!raw) return emptyLocalState();
  try {
    const parsed = JSON.parse(raw);
    return { actionItems: Array.isArray(parsed.actionItems) ? parsed.actionItems : [] };
  } catch { return emptyLocalState(); }
}
function readLocal(key) { try { return localStorage.getItem(key); } catch { return null; } }
function localKey(userId) { return `${STORAGE_PREFIX}${userId}`; }
let localId = 0;
function newLocalId() { localId += 1; return `prep_${Date.now()}_${localId}`; }

export const useProgressStore = defineStore("progress", {
  state: () => ({
    assessmentHistory: [], // always loaded from the authenticated server API
    actionItems: [],       // non-clinical checklist only; browser-local, account-partitioned
    currentUserId: null,
    historyLoading: false,
    historyError: null,
    _hydrated: false,
  }),
  getters: {
    latestAssessment: (state) => state.assessmentHistory.length ? state.assessmentHistory[0] : null,
    previousAssessment: (state) => state.assessmentHistory.length > 1 ? state.assessmentHistory[1] : null,
    hasHistory: (state) => state.assessmentHistory.length > 0,
    actionsByCategory: (state) => {
      const groups = { prepare: [], questions: [] };
      for (const item of state.actionItems) if (groups[item.category]) groups[item.category].push(item);
      return groups;
    },
    completionPct: (state) => {
      if (!state.actionItems.length) return 0;
      return Math.round((state.actionItems.filter((item) => item.done).length / state.actionItems.length) * 100);
    },
    trendFor: (state) => (diseaseId) => {
      const latest = state.assessmentHistory[0]?.results?.find((item) => item.disease === diseaseId);
      const previous = state.assessmentHistory[1]?.results?.find((item) => item.disease === diseaseId);
      if (!latest || !previous || latest.risk === null || previous.risk === null) return null;
      const delta = latest.risk - previous.risk;
      return { direction: Math.abs(delta) < 0.01 ? "flat" : delta > 0 ? "up" : "down", deltaPct: Math.round(Math.abs(delta) * 100) };
    },
  },
  actions: {
    hydrate(userId) {
      if (!userId) { this.clearInMemory(); return false; }
      if (this._hydrated && this.currentUserId === userId) return true;
      this.clearInMemory();
      this.currentUserId = userId;
      this.actionItems = parseLocal(readLocal(localKey(userId))).actionItems;
      this._hydrated = true;
      return true;
    },

    async loadServerHistory(userId) {
      if (!this.hydrate(userId)) return false;
      this.historyLoading = true;
      this.historyError = null;
      try {
        const data = await fetchAssessmentHistory(30);
        this.assessmentHistory = (data.items || []).map((entry) => ({
          id: entry.id,
          timestamp: entry.created_at,
          results: entry.results || [],
          status: entry.status,
          modelVersion: entry.model_version,
        }));
        return true;
      } catch (error) {
        this.historyError = error?.response?.data?.detail || error.message || "Could not load server-side assessment history.";
        return false;
      } finally { this.historyLoading = false; }
    },

    save() {
      if (!this.currentUserId || !this._hydrated) return;
      try { localStorage.setItem(localKey(this.currentUserId), JSON.stringify({ actionItems: this.actionItems })); }
      catch { /* checklist remains usable for this session */ }
    },

    addNextStepsForDisease(diseaseId) {
      if (!this._hydrated || !this.currentUserId) return;
      const steps = NEXT_STEPS[diseaseId];
      if (!steps) return;
      const additions = [
        ...(steps.preparation || []).map((text) => ({ category: "prepare", text })),
        ...(steps.questions || []).map((text) => ({ category: "questions", text })),
      ];
      for (const item of additions) {
        if (this.actionItems.some((saved) => saved.diseaseId === diseaseId && saved.text === item.text)) continue;
        this.actionItems.push({
          id: newLocalId(), diseaseId, category: item.category, text: item.text,
          note: "Appointment-preparation prompt only. It is not a test order or treatment instruction.",
          done: false, addedAt: new Date().toISOString(),
        });
      }
      this.save();
    },

    toggleAction(id) {
      const item = this.actionItems.find((entry) => entry.id === id);
      if (!item) return;
      item.done = !item.done;
      item.completedAt = item.done ? new Date().toISOString() : null;
      this.save();
    },
    removeAction(id) { this.actionItems = this.actionItems.filter((item) => item.id !== id); this.save(); },
    clearChecklist() { this.actionItems = []; this.save(); },
    clearInMemory() {
      this.assessmentHistory = [];
      this.actionItems = [];
      this.currentUserId = null;
      this.historyLoading = false;
      this.historyError = null;
      this._hydrated = false;
    },
  },
});
