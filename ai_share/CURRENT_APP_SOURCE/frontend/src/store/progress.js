import { defineStore } from "pinia";
import { fetchAssessmentHistory } from "../api/client";
import { NEXT_STEPS } from "../assets/nextSteps";
import { DISEASE_DISPLAY_NAMES } from "../assets/diseaseNames";

const STORAGE_PREFIX = "onehealth_preparation_v4_user_";
const LEGACY_STORAGE_PREFIX = "onehealth_preparation_v3_user_";
const SUPPORTED_DISEASES = Object.keys(NEXT_STEPS);
const VALID_CATEGORIES = new Set(["prepare", "questions"]);

function emptyLocalState() {
  return { roadmapIds: [], actionItems: [] };
}

function parseLocal(raw) {
  if (!raw) return emptyLocalState();
  try {
    const parsed = JSON.parse(raw);
    const sourceItems = Array.isArray(parsed.actionItems) ? parsed.actionItems : [];
    const actionItems = sourceItems
      .filter((item) => item && typeof item === "object"
        && SUPPORTED_DISEASES.includes(item.diseaseId)
        && typeof item.text === "string" && item.text.trim())
      .map((item) => ({
        id: typeof item.id === "string" && item.id ? item.id : newLocalId(),
        diseaseId: item.diseaseId,
        category: VALID_CATEGORIES.has(item.category) ? item.category : "prepare",
        text: item.text.trim().slice(0, 240),
        note: typeof item.note === "string" ? item.note.slice(0, 300) : "",
        done: item.done === true,
        addedAt: typeof item.addedAt === "string" ? item.addedAt : new Date().toISOString(),
        completedAt: typeof item.completedAt === "string" ? item.completedAt : null,
      }));
    const requestedIds = Array.isArray(parsed.roadmapIds) ? parsed.roadmapIds : [];
    const roadmapIds = [...new Set([
      ...requestedIds.filter((id) => SUPPORTED_DISEASES.includes(id)),
      ...actionItems.map((item) => item.diseaseId),
    ])];
    return { roadmapIds, actionItems };
  } catch {
    return emptyLocalState();
  }
}

function readLocal(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function localKey(userId) { return `${STORAGE_PREFIX}${userId}`; }
function legacyLocalKey(userId) { return `${LEGACY_STORAGE_PREFIX}${userId}`; }

let localId = 0;
function newLocalId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `prep_${crypto.randomUUID()}`;
  }
  localId += 1;
  return `prep_${Date.now()}_${localId}`;
}

function makePromptItem(diseaseId, category, text) {
  return {
    id: newLocalId(), diseaseId, category,
    text: String(text).trim().slice(0, 240),
    note: "Appointment-preparation prompt only. It is not a test order or treatment instruction.",
    done: false, addedAt: new Date().toISOString(), completedAt: null,
  };
}

export const useProgressStore = defineStore("progress", {
  state: () => ({
    assessmentHistory: [],
    roadmapIds: [],
    actionItems: [],
    currentUserId: null,
    historyLoading: false,
    historyError: null,
    _hydrated: false,
  }),
  getters: {
    latestAssessment: (state) => state.assessmentHistory.length ? state.assessmentHistory[0] : null,
    previousAssessment: (state) => state.assessmentHistory.length > 1 ? state.assessmentHistory[1] : null,
    hasHistory: (state) => state.assessmentHistory.length > 0,
    roadmaps: (state) => state.roadmapIds.map((diseaseId) => {
      const items = state.actionItems.filter((item) => item.diseaseId === diseaseId);
      const completedCount = items.filter((item) => item.done).length;
      return {
        diseaseId,
        title: DISEASE_DISPLAY_NAMES[diseaseId] || diseaseId,
        items,
        completedCount,
        remainingCount: items.length - completedCount,
        completionPct: items.length ? Math.round((completedCount / items.length) * 100) : 0,
        isComplete: items.length > 0 && completedCount === items.length,
      };
    }),
    availableRoadmapIds: (state) => SUPPORTED_DISEASES.filter((id) => !state.roadmapIds.includes(id)),
    actionsByCategory: (state) => {
      const groups = { prepare: [], questions: [] };
      for (const item of state.actionItems) if (groups[item.category]) groups[item.category].push(item);
      return groups;
    },
    completionPct: (state) => state.actionItems.length
      ? Math.round((state.actionItems.filter((item) => item.done).length / state.actionItems.length) * 100) : 0,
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
      const normalizedUserId = String(userId);
      if (this._hydrated && this.currentUserId === normalizedUserId) return true;
      this.clearInMemory();
      this.currentUserId = normalizedUserId;
      const currentRaw = readLocal(localKey(normalizedUserId));
      const legacyRaw = currentRaw ? null : readLocal(legacyLocalKey(normalizedUserId));
      const parsed = parseLocal(currentRaw || legacyRaw);
      this.roadmapIds = parsed.roadmapIds;
      this.actionItems = parsed.actionItems;
      this._hydrated = true;
      // Migrate only the matching account's previous key; do not import global legacy data.
      if (!currentRaw && legacyRaw) this.save();
      return true;
    },
    async loadServerHistory(userId) {
      if (!this.hydrate(userId)) return false;
      this.historyLoading = true;
      this.historyError = null;
      try {
        const data = await fetchAssessmentHistory(30);
        this.assessmentHistory = (data.items || []).map((entry) => ({
          id: entry.id, timestamp: entry.created_at, results: entry.results || [],
          status: entry.status, modelVersion: entry.model_version,
        }));
        return true;
      } catch (error) {
        this.historyError = error?.response?.data?.detail || error.message || "Could not load server-side assessment history.";
        return false;
      } finally { this.historyLoading = false; }
    },
    save() {
      if (!this.currentUserId || !this._hydrated) return;
      try {
        localStorage.setItem(localKey(this.currentUserId), JSON.stringify({ roadmapIds: this.roadmapIds, actionItems: this.actionItems }));
      } catch { /* Keep the current in-memory session usable if storage is unavailable. */ }
    },
    addRoadmap(diseaseId, withDefaults = true) {
      if (!this._hydrated || !this.currentUserId || !SUPPORTED_DISEASES.includes(diseaseId)) return false;
      if (!this.roadmapIds.includes(diseaseId)) this.roadmapIds.push(diseaseId);
      if (withDefaults) {
        const steps = NEXT_STEPS[diseaseId] || {};
        const additions = [
          ...(steps.preparation || []).map((text) => ({ category: "prepare", text })),
          ...(steps.questions || []).map((text) => ({ category: "questions", text })),
        ];
        for (const addition of additions) {
          const exists = this.actionItems.some((item) => item.diseaseId === diseaseId
            && item.category === addition.category && item.text.toLowerCase() === addition.text.toLowerCase());
          if (!exists) this.actionItems.push(makePromptItem(diseaseId, addition.category, addition.text));
        }
      }
      this.save();
      return true;
    },
    addNextStepsForDisease(diseaseId) {
      // Compatibility for the existing Results / NextSteps flow.
      return this.addRoadmap(diseaseId, true);
    },
    addTask(diseaseId, text, category = "prepare") {
      if (!this._hydrated || !this.currentUserId || !SUPPORTED_DISEASES.includes(diseaseId)) return null;
      const cleanText = String(text || "").trim().slice(0, 240);
      if (!cleanText) return null;
      if (!this.roadmapIds.includes(diseaseId)) this.addRoadmap(diseaseId, false);
      const safeCategory = VALID_CATEGORIES.has(category) ? category : "prepare";
      const existing = this.actionItems.find((item) => item.diseaseId === diseaseId
        && item.category === safeCategory && item.text.toLowerCase() === cleanText.toLowerCase());
      if (existing) return existing;
      const item = makePromptItem(diseaseId, safeCategory, cleanText);
      this.actionItems.push(item);
      this.save();
      return item;
    },
    toggleAction(id) {
      const item = this.actionItems.find((entry) => entry.id === id);
      if (!item) return;
      item.done = !item.done;
      item.completedAt = item.done ? new Date().toISOString() : null;
      this.save();
    },
    removeAction(id) { this.actionItems = this.actionItems.filter((item) => item.id !== id); this.save(); },
    removeRoadmap(diseaseId) {
      if (!this.roadmapIds.includes(diseaseId)) return;
      this.roadmapIds = this.roadmapIds.filter((id) => id !== diseaseId);
      this.actionItems = this.actionItems.filter((item) => item.diseaseId !== diseaseId);
      this.save();
    },
    clearChecklist() { this.actionItems = []; this.save(); },
    clearInMemory() {
      this.assessmentHistory = [];
      this.roadmapIds = [];
      this.actionItems = [];
      this.currentUserId = null;
      this.historyLoading = false;
      this.historyError = null;
      this._hydrated = false;
    },
  },
});
