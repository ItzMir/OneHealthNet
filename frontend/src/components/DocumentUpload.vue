<template>
  <div class="doc-upload glass-panel" :class="{ dragging: isDragging }">
    <div
      class="drop-zone"
      @dragover.prevent="isDragging = true"
      @dragleave.prevent="isDragging = false"
      @drop.prevent="onDrop"
      @click="fileInput.click()"
    >
      <input ref="fileInput" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" class="hidden-input" @change="onFileSelected" />

      <div v-if="!loading && !result" class="drop-content">
        <div class="upload-icon" aria-hidden="true">
          <svg viewBox="0 0 48 48" width="34" height="34">
            <path d="M24 6v24M24 6l-9 9M24 6l9 9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
            <path d="M8 32v6a4 4 0 0 0 4 4h24a4 4 0 0 0 4-4v-6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" />
          </svg>
        </div>
        <p class="drop-title">Drop a prescription or lab report here</p>
        <p class="drop-sub">PDF, PNG, or JPG · we'll pull out any values we can recognize for you to confirm</p>
      </div>

      <div v-if="loading" class="drop-content">
        <div class="spinner" aria-hidden="true"></div>
        <p class="drop-title">Reading your document...</p>
      </div>
    </div>

    <div v-if="error" class="upload-error">{{ error }}</div>

    <transition name="page-fade">
      <div v-if="result && !loading" class="result-panel">
        <div v-if="result.warning" class="upload-warning">{{ result.warning }}</div>

        <template v-if="Object.keys(result.extracted).length">
          <p class="result-heading">
            Found {{ Object.keys(result.extracted).length }} value{{ Object.keys(result.extracted).length === 1 ? "" : "s" }} —
            uncheck anything that looks wrong before applying.
          </p>
          <div class="extracted-grid">
            <label v-for="(value, key) in result.extracted" :key="key" class="extracted-item">
              <input type="checkbox" v-model="accepted[key]" />
              <span class="extracted-label">{{ labelFor(key) }}</span>
              <span class="extracted-value">{{ value }} {{ unitFor(key) }}</span>
            </label>
          </div>
          <div class="result-actions">
            <button class="btn btn-primary" @click="apply">Apply to my assessment</button>
            <button class="btn btn-ghost" @click="reset">Try another file</button>
          </div>
        </template>
        <template v-else>
          <button class="btn btn-ghost" @click="reset">Try another file</button>
        </template>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { reactive, ref } from "vue";

import { extractDocument } from "../api/client";
import { FIELD_LABELS } from "../assets/formFields";

const emit = defineEmits(["applied"]);

const fileInput = ref(null);
const isDragging = ref(false);
const loading = ref(false);
const error = ref("");
const result = ref(null);
const accepted = reactive({});

function labelFor(key) {
  return FIELD_LABELS[key]?.label || key;
}
function unitFor(key) {
  return FIELD_LABELS[key]?.unit ? `(${FIELD_LABELS[key].unit})` : "";
}

async function handleFile(file) {
  if (!file) return;
  loading.value = true;
  error.value = "";
  result.value = null;
  try {
    const data = await extractDocument(file);
    result.value = data;
    Object.keys(data.extracted).forEach((k) => (accepted[k] = true));
  } catch (err) {
    error.value =
      err.response?.data?.detail || "Couldn't reach the extraction service. Make sure the backend is running.";
  } finally {
    loading.value = false;
  }
}

function onFileSelected(e) {
  handleFile(e.target.files[0]);
}

function onDrop(e) {
  isDragging.value = false;
  handleFile(e.dataTransfer.files[0]);
}

function apply() {
  const values = {};
  for (const [key, value] of Object.entries(result.value.extracted)) {
    if (accepted[key]) values[key] = value;
  }
  emit("applied", values);
  reset();
}

function reset() {
  result.value = null;
  error.value = "";
  if (fileInput.value) fileInput.value.value = "";
}
</script>

<style scoped>
.doc-upload {
  padding: 22px;
  margin-bottom: 26px;
  transition: border-color 0.2s ease;
}

.doc-upload.dragging {
  border-color: var(--teal-soft);
}

.drop-zone {
  cursor: pointer;
  border: 1px dashed var(--border-glass-strong);
  border-radius: var(--radius-md);
  padding: 26px;
  text-align: center;
  transition: background 0.2s ease;
}

.drop-zone:hover {
  background: rgba(45, 212, 191, 0.04);
}

.hidden-input {
  display: none;
}

.drop-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.upload-icon {
  color: var(--teal-soft);
  margin-bottom: 4px;
}

.drop-title {
  font-weight: 600;
  color: var(--text-primary);
  font-size: 0.94rem;
}

.drop-sub {
  font-size: 0.8rem;
  color: var(--text-muted);
}

.spinner {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  border: 3px solid rgba(45, 212, 191, 0.2);
  border-top-color: var(--teal-soft);
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.upload-error {
  margin-top: 14px;
  color: var(--risk-veryhigh);
  font-size: 0.85rem;
}

.upload-warning {
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  background: rgba(251, 191, 36, 0.1);
  color: var(--risk-moderate);
  font-size: 0.83rem;
}

.result-panel {
  margin-top: 16px;
}

.result-heading {
  font-size: 0.85rem;
  margin-bottom: 12px;
}

.extracted-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.extracted-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-glass);
  font-size: 0.82rem;
  cursor: pointer;
}

.extracted-item input {
  width: auto;
  accent-color: var(--teal);
}

.extracted-label {
  flex: 1;
  color: var(--text-secondary);
}

.extracted-value {
  font-family: var(--font-mono);
  color: var(--teal-soft);
}

.result-actions {
  margin-top: 18px;
  display: flex;
  gap: 12px;
}

@media (max-width: 720px) {
  .extracted-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 480px) {
  .extracted-grid {
    grid-template-columns: 1fr;
  }
}
</style>
