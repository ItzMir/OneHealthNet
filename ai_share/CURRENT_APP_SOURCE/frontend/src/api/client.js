import axios from "axios";
import { reactive } from "vue";
import { MOCK_DISEASES, MOCK_METRICS } from "./mockData";

const baseURL = import.meta.env.VITE_API_BASE_URL || "/api";
const http = axios.create({ baseURL, timeout: 20000, withCredentials: true });

let accessToken = null;
export function setAccessToken(value) { accessToken = value || null; }
export function clearAccessToken() { accessToken = null; }
export function getAccessToken() { return accessToken; }

function getCookie(name) {
  const prefix = `${name}=`;
  const item = document.cookie.split(";").map((v) => v.trim()).find((v) => v.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

http.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  const csrf = getCookie("ohn_csrf");
  if (csrf && ["post", "put", "patch", "delete"].includes((config.method || "get").toLowerCase())) {
    config.headers["X-CSRF-Token"] = csrf;
  }
  return config;
});

export const apiStatus = reactive({ checked: false, usingMock: false });

async function withFallback(fn, fallback) {
  try {
    const result = await fn();
    apiStatus.checked = true;
    apiStatus.usingMock = false;
    return result;
  } catch (error) {
    apiStatus.checked = true;
    apiStatus.usingMock = true;
    console.warn("[OneHealthNet API] Read-only public information is using fallback data:", error.message);
    return fallback();
  }
}

export async function fetchDiseases() {
  return withFallback(async () => (await http.get("/diseases")).data.diseases, () => MOCK_DISEASES);
}

export async function fetchDisease(id) {
  return withFallback(async () => (await http.get(`/diseases/${id}`)).data, () => MOCK_DISEASES.find((d) => d.id === id) || null);
}

export async function fetchResearchMetrics() {
  return withFallback(async () => (await http.get("/research/metrics")).data.metrics, () => MOCK_METRICS);
}

export async function registerAccount(payload) {
  return (await http.post("/auth/register", payload)).data;
}
export async function verifyEmail(payload) {
  return (await http.post("/auth/verify-email", payload)).data;
}
export async function resendVerification(payload) {
  return (await http.post("/auth/resend-verification", payload)).data;
}
export async function loginAccount(payload) {
  return (await http.post("/auth/login", payload)).data;
}
export async function refreshSession() {
  return (await http.post("/auth/refresh")).data;
}
export async function logoutAccount() {
  return (await http.post("/auth/logout")).data;
}
export async function requestPasswordReset(payload) {
  return (await http.post("/auth/forgot-password", payload)).data;
}
export async function resetPassword(payload) {
  return (await http.post("/auth/reset-password", payload)).data;
}
export async function fetchProfile() {
  return (await http.get("/account/profile")).data;
}
export async function updateProfile(payload) {
  return (await http.put("/account/profile", payload)).data;
}
export async function fetchSettings() {
  return (await http.get("/account/settings")).data;
}
export async function updateSettings(payload) {
  return (await http.put("/account/settings", payload)).data;
}
export async function changePassword(payload) {
  return (await http.post("/account/change-password", payload)).data;
}


export async function fetchClinicalKnowledgeStatus() {
  return (await http.get("/clinical-knowledge/status")).data;
}

export async function createAssessment(payload) {
  return (await http.post("/assessments", payload, { timeout: 120000 })).data;
}

export async function fetchAssessmentHistory(limit = 20) {
  return (await http.get("/assessments", { params: { limit }, timeout: 30000 })).data;
}

export async function fetchAssessment(assessmentId) {
  return (await http.get(`/assessments/${encodeURIComponent(assessmentId)}`, { timeout: 30000 })).data;
}

export async function generatePreparationGuide(assessmentId) {
  return (await http.post(
    `/assessments/${encodeURIComponent(assessmentId)}/preparation-guide`,
    {},
    { timeout: 150000 },
  )).data;
}

export async function fetchDevRagPreview(assessmentId) {
  return (await http.post(
    `/dev/rag/assessments/${encodeURIComponent(assessmentId)}/preview`,
    { synthetic_only: true },
    { timeout: 120000 },
  )).data;
}

// Legacy prediction endpoint retained for controlled internal checks only.
export async function predictRisks(payload) {
  const result = await http.post("/predict", payload, { timeout: 60000 });
  apiStatus.checked = true;
  apiStatus.usingMock = false;
  return result.data;
}

export async function extractDocument(file) {
  const form = new FormData();
  form.append("file", file);
  return (await http.post("/extract-document", form, {
    headers: { "Content-Type": "multipart/form-data" }, timeout: 60000,
  })).data;
}

// Kept only because the legacy research component remains in the source tree;
// it is no longer routed or presented in the patient-facing application.
export async function askResearchAssistant(question) {
  return (await http.post("/research-assistant/ask", { question }, { timeout: 45000 })).data;
}

export default http;
