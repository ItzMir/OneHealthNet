<template>
  <div class="doc-upload glass-panel" :class="{ dragging: isDragging }">
    <div class="drop-zone" @dragover.prevent="isDragging = true" @dragleave.prevent="isDragging = false"
      @drop.prevent="onDrop" @click="fileInput.click()" @keydown.enter.prevent="fileInput.click()"
      @keydown.space.prevent="fileInput.click()" role="button" tabindex="0"
      aria-label="Choose or drop a laboratory report or prescription">
      <input ref="fileInput" type="file" accept=".pdf,.png,.jpg,.jpeg,.webp" class="hidden-input"
        @click.stop @change="onFileSelected" />
      <div v-if="!loading && !result" class="drop-content">
        <div class="upload-icon" aria-hidden="true"><svg viewBox="0 0 48 48" width="34" height="34">
          <path d="M24 6v24M24 6l-9 9M24 6l9 9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M8 32v6a4 4 0 0 0 4 4h24a4 4 0 0 0 4-4v-6" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" />
        </svg></div>
        <p class="drop-title">Drop a prescription or lab report here</p>
        <p class="drop-sub">PDF, PNG, or JPG · maximum 15 MB · review every value before applying</p>
      </div>
      <div v-if="loading" class="drop-content" aria-live="polite"><div class="spinner" aria-hidden="true"></div><p class="drop-title">Reading your document…</p></div>
    </div>

    <div v-if="error" class="upload-error" role="alert">{{ error }}</div>
    <transition name="page-fade">
      <div v-if="result && !loading" class="result-panel">
        <div v-if="result.warning" class="upload-warning">{{ result.warning }}</div>
        <div v-if="reviewOnlyFields.length" class="review-only-fields">
          <strong>Not imported automatically</strong>
          <p>These labels had conflicting candidate values or units that do not match the assessment field. Check the original report and enter the correct current value manually.</p>
          <ul>
            <li v-for="entry in reviewOnlyFields" :key="entry.key">
              <strong>{{ labelFor(entry.key) }}</strong> — {{ reviewReason(entry.detail.unit_status) }}
              <span v-for="(candidate, index) in (entry.detail.candidate_values || [])" :key="index">
                {{ typeof candidate === "string" ? candidate : `${candidate.value ?? "unreadable"} ${candidate.reported_unit || ""} · ${candidate.page_reference || "page not detected"} · ${candidate.source_line}` }}
              </span>
              <span v-if="entry.detail.source_line">{{ entry.detail.source_line }}</span>
            </li>
          </ul>
        </div>
        <template v-if="Object.keys(result.extracted || {}).length">
          <p class="result-heading">Found {{ Object.keys(result.extracted).length }} possible value(s). Check each source line and unit. Values are never applied until you confirm them.</p>
          <div v-if="result.date_mentions?.length" class="date-review"><strong>Date text found:</strong> {{ result.date_mentions.join(" · ") }}<span>Dates are not assigned to results automatically. Confirm the report date from the original document.</span></div>
          <div class="extracted-grid">
            <div v-for="(value, key) in result.extracted" :key="key" class="extracted-item">
              <label class="extracted-main" :for="`accept-${key}`"><input :id="`accept-${key}`" type="checkbox" v-model="accepted[key]" />
                <span class="extracted-label">{{ labelFor(key) }}</span><span class="extracted-value">{{ value }} {{ unitFor(key) }}</span></label>
              <p v-if="hasExistingValue(key)" class="existing-note">Current assessment value: {{ props.currentValues[key] }} {{ unitFor(key) }}. It will be kept unless you explicitly select this imported value.</p>
              <p v-if="fieldDetail(key)" class="unit-note">Document unit: {{ fieldDetail(key).reported_unit || "not detected" }} · expected field unit: {{ fieldDetail(key).expected_unit || unitFor(key) }} · {{ unitStatusLabel(fieldDetail(key).unit_status) }}<span v-if="fieldDetail(key).page_reference"> · {{ fieldDetail(key).page_reference }}</span><span v-if="fieldDetail(key).candidate_count > 1"> · multiple matching result lines; verify manually</span></p>
              <p v-if="sourceLine(key)" class="source-line">Source text: {{ sourceLine(key) }}</p>
              <p v-for="(line, index) in (fieldDetail(key)?.candidate_values || [])" :key="index" class="source-line">Additional matching line: {{ typeof line === "string" ? line : line.source_line }}</p>
            </div>
          </div>
          <p class="review-warning">Extraction can misread tables, decimal marks, reference ranges, old results, or OCR text. Compare each selected value with the original report before continuing.</p>
          <div class="result-actions"><button class="btn btn-primary" type="button" @click="apply">Apply selected values</button><button class="btn btn-ghost" type="button" @click="reset">Try another file</button></div>
        </template>
        <template v-else><p class="result-heading">No values passed the import checks. Nothing has been added to your assessment.</p><button class="btn btn-ghost" type="button" @click="reset">Try another file</button></template>
      </div>
    </transition>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from "vue";
import { extractDocument } from "../api/client";
import { FIELD_LABELS } from "../assets/formFields";

const props = defineProps({ currentValues: { type: Object, default: () => ({}) } });
const emit = defineEmits(["applied"]);
const MAX_FILE_BYTES = 15 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp"];
const fileInput = ref(null);
const isDragging = ref(false);
const loading = ref(false);
const error = ref("");
const result = ref(null);
const accepted = reactive({});
const reviewOnlyFields = computed(() => Object.entries(result.value?.field_details || {})
  .filter(([key, detail]) => !(key in (result.value?.extracted || {}))
    && ["unsupported", "ambiguous"].includes(detail?.unit_status))
  .map(([key, detail]) => ({ key, detail })));

function reviewReason(status) {
  return status === "ambiguous" ? "multiple different values found" : "unit does not match this assessment field";
}

function labelFor(key) { return FIELD_LABELS[key]?.label || key; }
function unitFor(key) { return FIELD_LABELS[key]?.unit || ""; }
function hasExistingValue(key) {
  const value = props.currentValues?.[key];
  return value !== null && value !== undefined && value !== "";
}
function fieldDetail(key) { return result.value?.field_details?.[key] || null; }
function sourceLine(key) { return result.value?.matched_lines?.[key] || fieldDetail(key)?.source_line || ""; }
function unitStatusLabel(status) {
  return ({ matched: "unit matched", converted: "unit converted to the assessment unit",
    not_detected: "unit not found; manual verification required", unsupported: "unit not supported; value was not imported" })[status] || "manual verification required";
}

async function handleFile(file) {
  if (!file) return;
  const extension = `.${String(file.name || "").split(".").pop()}`.toLowerCase();
  if (!ALLOWED_EXTENSIONS.includes(extension)) { error.value = "Unsupported file type. Choose a PDF, PNG, JPG, JPEG, or WEBP file."; return; }
  if (file.size > MAX_FILE_BYTES) { error.value = "The file is larger than the 15 MB upload limit."; return; }
  if (file.size <= 0) { error.value = "The selected file is empty."; return; }
  loading.value = true; error.value = ""; result.value = null;
  Object.keys(accepted).forEach((key) => delete accepted[key]);
  try {
    const data = await extractDocument(file);
    result.value = data;
    for (const key of Object.keys(data.extracted || {})) {
      const detail = data.field_details?.[key] || {};
      const status = detail.unit_status;
      const unitVerified = (!status || status === "matched" || status === "converted")
        && Number(detail.candidate_count || 1) === 1;
      // Populated fields, missing units and repeated values require explicit user opt-in.
      accepted[key] = !hasExistingValue(key) && unitVerified;
    }
  } catch (err) {
    error.value = err.response?.data?.detail || "Couldn't reach the extraction service. Make sure the backend is running.";
  } finally { loading.value = false; }
}
function onFileSelected(event) { handleFile(event.target.files?.[0]); }
function onDrop(event) { isDragging.value = false; handleFile(event.dataTransfer.files?.[0]); }
function apply() {
  const values = {};
  for (const [key, value] of Object.entries(result.value?.extracted || {})) if (accepted[key] === true) values[key] = value;
  if (!Object.keys(values).length) { error.value = "No values were selected. Your existing assessment values have not been changed."; return; }
  emit("applied", values);
  reset();
}
function reset() {
  result.value = null; error.value = "";
  Object.keys(accepted).forEach((key) => delete accepted[key]);
  if (fileInput.value) fileInput.value.value = "";
}
</script>

<style scoped>
.doc-upload{padding:22px;margin-bottom:26px;transition:border-color .2s ease}.doc-upload.dragging{border-color:var(--teal-soft)}.drop-zone{cursor:pointer;border:1px dashed var(--border-glass-strong);border-radius:var(--radius-md);padding:26px;text-align:center;transition:background .2s ease}.drop-zone:hover,.drop-zone:focus-visible{background:rgba(45,212,191,.04);outline:2px solid var(--teal-soft);outline-offset:2px}.hidden-input{display:none}.drop-content{display:flex;flex-direction:column;align-items:center;gap:8px}.upload-icon{color:var(--teal-soft);margin-bottom:4px}.drop-title{font-weight:600;color:var(--text-primary);font-size:.94rem}.drop-sub{font-size:.8rem;color:var(--text-muted)}.spinner{width:26px;height:26px;border-radius:50%;border:3px solid rgba(45,212,191,.2);border-top-color:var(--teal-soft);animation:spin .8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.upload-error{margin-top:14px;color:var(--risk-veryhigh);font-size:.85rem}.review-only-fields{margin:12px 0;padding:12px;border:1px solid var(--border-glass);border-radius:10px;background:rgba(251,191,36,.05)}.review-only-fields>strong{font-size:.8rem}.review-only-fields p,.review-only-fields li{font-size:.72rem;line-height:1.5;color:var(--text-secondary);margin-top:6px}.review-only-fields ul{padding-left:18px}.review-only-fields li span{display:block;color:var(--text-muted);overflow-wrap:anywhere}.upload-warning{margin-top:14px;padding:10px 14px;border-radius:var(--radius-sm);background:rgba(251,191,36,.1);color:var(--risk-moderate);font-size:.83rem}.result-panel{margin-top:16px}.result-heading{font-size:.85rem;line-height:1.55;margin-bottom:12px}.date-review{display:flex;flex-direction:column;gap:4px;padding:10px 12px;margin-bottom:12px;border:1px solid var(--border-glass);border-radius:9px;font-size:.77rem;color:var(--text-secondary)}.date-review span{color:var(--text-muted);line-height:1.45}.extracted-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}.extracted-item{min-width:0;padding:10px 12px;border-radius:var(--radius-sm);border:1px solid var(--border-glass)}.extracted-main{display:flex;align-items:center;gap:8px;font-size:.82rem;cursor:pointer}.extracted-main input{width:auto;accent-color:var(--teal);flex:0 0 auto}.extracted-label{flex:1;color:var(--text-secondary)}.extracted-value{font-family:var(--font-mono);color:var(--teal-soft);white-space:nowrap}.existing-note,.unit-note,.source-line{font-size:.68rem;line-height:1.45;color:var(--text-muted);margin:7px 0 0}.existing-note{color:var(--risk-moderate)}.source-line{overflow-wrap:anywhere}.review-warning{font-size:.75rem;line-height:1.55;color:var(--risk-moderate);margin-top:14px}.result-actions{margin-top:18px;display:flex;gap:12px;flex-wrap:wrap}@media(max-width:720px){.extracted-grid{grid-template-columns:1fr}}
</style>
