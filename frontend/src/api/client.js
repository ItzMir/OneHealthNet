import axios from "axios";
import { reactive } from "vue";

import { MOCK_DISEASES, MOCK_METRICS } from "./mockData";

const baseURL = import.meta.env.VITE_API_BASE_URL || "/api";

const http = axios.create({ baseURL, timeout: 8000 });

// Reactive so components (e.g. a "demo mode" banner) can react to it directly.
// usingMock stays `false` until the first request either succeeds or fails,
// so we never flash a "demo" banner before we've actually checked.
export const apiStatus = reactive({ checked: false, usingMock: false });

async function withFallback(fn, fallback) {
  try {
    const result = await fn();
    apiStatus.checked = true;
    apiStatus.usingMock = false;
    return result;
  } catch (err) {
    apiStatus.checked = true;
    apiStatus.usingMock = true;
    console.warn("[api] backend unreachable, showing demo data:", err.message);
    return fallback();
  }
}

// Kept for any non-reactive call sites (e.g. plain JS checks).
export function isUsingMockData() {
  return apiStatus.usingMock;
}

export async function fetchDiseases() {
  return withFallback(
    async () => (await http.get("/diseases")).data.diseases,
    () => MOCK_DISEASES
  );
}

export async function fetchDisease(id) {
  return withFallback(
    async () => (await http.get(`/diseases/${id}`)).data,
    () => MOCK_DISEASES.find((d) => d.id === id) || null
  );
}

export async function fetchResearchMetrics() {
  return withFallback(
    async () => (await http.get("/research/metrics")).data.metrics,
    () => MOCK_METRICS
  );
}

export async function predictRisks(payload) {
  try {
    const result = await http.post("/predict", payload, { timeout: 30000 });
    apiStatus.checked = true;
    apiStatus.usingMock = false;
    return result.data;
  } catch (err) {
    apiStatus.checked = true;
    apiStatus.usingMock = false;
    throw new Error(
      err?.response?.data?.detail ||
      err?.message ||
      "OneHealthNet backend is unavailable. Start FastAPI and try again."
    );
  }
}

export async function extractDocument(file) {
  const form = new FormData();
  form.append("file", file);
  // No mock fallback here on purpose: if the backend is down, document
  // extraction simply isn't available (there's no meaningful offline demo
  // for OCR), so the caller shows an explicit error instead.
  const { data } = await http.post("/extract-document", form, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 30000,
  });
  return data;
}

export async function askResearchAssistant(question) {
  const { data } = await http.post(
    "/research-assistant/ask",
    { question },
    { timeout: 45000 }
  );

  return data;
}

export default http;
