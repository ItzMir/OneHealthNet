<template>
  <section class="post-prediction-catalogue glass-panel">
    <div class="catalogue-heading">
      <div>
        <span class="eyebrow">Local research preview · synthetic development only</span>
        <h2>Post-prediction investigation topics</h2>
        <p class="catalogue-intro">
          Source-discovered investigation topics across all seven disease areas, shown after the screening prediction.
          Prediction scores only affect display order; they do not establish a clinical indication.
        </p>
      </div>
      <span class="catalogue-badge">NOT A TEST ORDER</span>
    </div>

    <div v-if="loading" class="catalogue-state">Loading the local CIDE research catalogue…</div>
    <div v-else-if="error" class="catalogue-state catalogue-error" role="alert">
      <p>{{ error }}</p>
      <button class="catalogue-retry" type="button" @click="loadCatalogue(true)">Retry catalogue</button>
    </div>
    <template v-else-if="catalogue">
      <div class="catalogue-warning">
        These are automated source-discovery records, not clinically validated recommendations. All candidate source
        material remains pending/unreviewed or has missing/pending rights metadata. Applicability is not established
        unless an explicitly extracted condition pattern can be evaluated—and even a pattern match is not eligibility.
        Use only with synthetic development assessments.
      </div>

      <div class="catalogue-metrics">
        <div><strong>{{ catalogue.candidate_discovery_record_count }}</strong><span>source discovery records</span></div>
        <div><strong>{{ catalogue.unique_investigation_count }}</strong><span>distinct investigation topics</span></div>
        <div><strong>{{ catalogue.structured_condition_record_count }}</strong><span>records with a condition pattern</span></div>
        <div><strong>{{ diseaseAreaCount }}</strong><span>disease areas</span></div>
      </div>

      <div class="catalogue-controls">
        <label for="catalogue-disease-filter">Filter by disease area</label>
        <select id="catalogue-disease-filter" v-model="selectedDisease">
          <option value="all">All seven disease areas</option>
          <option v-for="(area, key) in catalogue.disease_coverage" :key="key" :value="key">
            {{ area.label }} ({{ area.unique_investigation_count }} topics)
          </option>
        </select>
      </div>

      <p class="catalogue-order-note">{{ catalogue.risk_score_priority_note }}</p>

      <div v-if="visibleItems.length" class="catalogue-list">
        <article v-for="item in visibleItems" :key="item.code" class="catalogue-item">
          <div class="item-heading">
            <div>
              <h3>{{ item.name }}</h3>
              <p class="item-code">{{ item.code }} · {{ item.kind }}</p>
            </div>
            <span class="item-count">{{ item.candidate_record_count }} source record(s)</span>
          </div>

          <div class="disease-tags">
            <span v-for="key in item.disease_keys" :key="key">
              {{ diseaseLabel(key) }}
            </span>
          </div>

          <p class="context-status" :class="contextClass(contextStatusFor(item))">
            {{ contextLabel(contextStatusFor(item)) }}
          </p>

          <p v-if="item.alternate_names?.length" class="alternate-names">
            Also extracted as: {{ item.alternate_names.join(", ") }}
          </p>
          <p v-if="item.context_warning_flags?.length" class="context-warnings">
            Source-context warning: {{ item.context_warning_flags.join(", ") }}
          </p>

          <details class="evidence-details">
            <summary>
              Evidence and source status ({{ item.evidence_records?.length || 0 }} extracted record(s),
              {{ item.source_references?.length || 0 }} distinct source reference(s))
            </summary>
            <div v-for="(evidence, index) in visibleEvidence(item)" :key="evidence.rule_id || index" class="evidence-record">
              <div class="evidence-meta">
                <strong>{{ diseaseLabel(evidence.disease_key) }}</strong>
                <span>{{ evidence.condition_parse_status || "condition status not recorded" }}</span>
              </div>
              <blockquote>{{ evidence.evidence_quote || "No exact evidence quote was retained." }}</blockquote>
              <p v-if="evidence.disease_terms_seen?.length" class="evidence-terms">
                Disease terms detected: {{ evidence.disease_terms_seen.join(", ") }}
              </p>
              <div v-for="source in (evidence.source_references || [])" :key="source.excerpt_id + ':' + source.source_code" class="source-status">
                <strong>{{ source.source_title || source.source_code || "Source title not recorded" }}</strong>
                <span>Page / location: {{ source.page_reference || source.section_title || "not recorded" }}</span>
                <span>Content: {{ source.review_status || "not recorded" }} · Source review: {{ source.source_review_status || "not recorded" }}</span>
                <span>Rights: {{ source.rights_review_status || "not recorded" }} · Metadata: {{ source.metadata_status || "not recorded" }}</span>
                <span>Excerpt ID: {{ source.excerpt_id || "not recorded" }}</span>
              </div>
            </div>
            <p v-if="(item.evidence_records?.length || 0) > 3" class="evidence-more">
              Showing the first 3 source-linked records here. The API catalogue retains all
              {{ item.evidence_records.length }} records for this investigation topic.
            </p>
            <p v-if="item.source_references?.length" class="source-summary">
              Aggregate review states are passed through unchanged. No source is promoted to approved by this preview.
            </p>
          </details>
        </article>
      </div>
      <div v-else class="catalogue-state">No investigation topics are recorded for this disease area in the current CIDE checkpoint.</div>

      <p class="catalogue-footer">
        Development only · synthetic only · not patient-visible production guidance · not a clinical recommendation ·
        not a test order. Have a qualified clinician review any investigation separately.
      </p>
    </template>
  </section>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { fetchDevRagPreview } from "../api/client";

const props = defineProps({
  assessmentId: { type: String, required: true },
});

const catalogue = ref(null);
const loading = ref(false);
const error = ref("");
const loadedAssessmentId = ref("");
const selectedDisease = ref("all");

const diseaseAreaCount = computed(() => Object.keys(catalogue.value?.disease_coverage || {}).length);

const visibleItems = computed(() => {
  const items = catalogue.value?.items || [];
  if (selectedDisease.value === "all") return items;
  return items.filter((item) => (item.disease_keys || []).includes(selectedDisease.value));
});

function diseaseLabel(key) {
  return catalogue.value?.disease_coverage?.[key]?.label
    || String(key || "Unknown").replaceAll("_", " ");
}

function contextStatusFor(item) {
  if (selectedDisease.value !== "all") {
    return item.disease_context_statuses?.[selectedDisease.value]
      || "applicability_not_established_no_condition_ast";
  }
  return item.overall_context_status;
}

function contextLabel(status) {
  const labels = {
    some_draft_condition_patterns_match_unvalidated:
      "Draft condition pattern overlaps recorded features — heuristic only, not validated eligibility.",
    context_unknown_or_not_evaluable:
      "Required context is missing or cannot be evaluated; applicability remains unknown.",
    draft_patterns_do_not_match_recorded_context:
      "The extracted draft condition pattern does not match the currently recorded context.",
    applicability_not_established_no_condition_ast:
      "Applicability not established — this candidate has no validated patient-condition rule.",
  };
  return labels[status] || "Applicability not established.";
}

function contextClass(status) {
  if (status === "some_draft_condition_patterns_match_unvalidated") return "context-caution";
  if (status === "draft_patterns_do_not_match_recorded_context") return "context-muted";
  return "context-unknown";
}

function visibleEvidence(item) {
  return (item.evidence_records || []).slice(0, 3);
}

async function loadCatalogue(force = false) {
  if (!props.assessmentId) return;
  if (!force && loadedAssessmentId.value === props.assessmentId && catalogue.value) return;

  loading.value = true;
  error.value = "";
  try {
    const response = await fetchDevRagPreview(props.assessmentId);
    const nextCatalogue = response?.post_prediction_investigation_catalogue;
    if (!nextCatalogue || !Array.isArray(nextCatalogue.items)) {
      throw new Error("The API response did not include the post-prediction CIDE catalogue. Check the backend patch and restart the API.");
    }
    catalogue.value = nextCatalogue;
    loadedAssessmentId.value = props.assessmentId;
    selectedDisease.value = "all";
  } catch (err) {
    error.value = err?.response?.data?.detail || err.message || "The local CIDE catalogue could not be loaded.";
  } finally {
    loading.value = false;
  }
}

watch(() => props.assessmentId, (assessmentId) => {
  if (assessmentId) loadCatalogue();
}, { immediate: true });
</script>

<style scoped>
.post-prediction-catalogue{margin-top:28px;padding:22px}
.catalogue-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:18px;flex-wrap:wrap}
.catalogue-heading h2{font-size:1.28rem;margin:8px 0}
.catalogue-intro{max-width:800px;font-size:.84rem;line-height:1.6;color:var(--text-secondary)}
.catalogue-badge{font-size:.65rem;letter-spacing:.05em;padding:6px 9px;border:1px solid rgba(245,158,11,.5);border-radius:999px;color:#fbbf24;white-space:nowrap}
.catalogue-warning{margin:16px 0;padding:12px;border:1px solid rgba(245,158,11,.4);border-radius:10px;font-size:.78rem;line-height:1.6;color:var(--text-secondary)}
.catalogue-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:16px 0}
.catalogue-metrics>div{padding:12px;border:1px solid var(--border-glass);border-radius:10px;display:flex;flex-direction:column;gap:4px}
.catalogue-metrics strong{font-size:1.25rem;color:var(--teal-soft);font-variant-numeric:tabular-nums}
.catalogue-metrics span{font-size:.7rem;color:var(--text-muted)}
.catalogue-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:16px 0}
.catalogue-controls label{font-size:.78rem;color:var(--text-secondary)}
.catalogue-controls select{min-width:240px;padding:8px 10px;border:1px solid var(--border-glass);border-radius:8px;background:var(--surface-elevated);color:var(--text-primary)}
.catalogue-order-note{font-size:.72rem;color:var(--text-muted);line-height:1.5;margin-bottom:14px}
.catalogue-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.catalogue-item{min-width:0;padding:14px;border:1px solid var(--border-glass);border-radius:12px;background:rgba(148,163,184,.035)}
.item-heading{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.item-heading h3{font-size:.95rem;margin:0}
.item-code{font-size:.64rem;color:var(--text-muted);margin-top:4px;overflow-wrap:anywhere}
.item-count{font-size:.65rem;color:var(--text-muted);text-align:right;white-space:nowrap}
.disease-tags{display:flex;gap:5px;flex-wrap:wrap;margin:10px 0}
.disease-tags span{font-size:.63rem;padding:4px 7px;border:1px solid var(--border-glass);border-radius:999px;color:var(--text-secondary)}
.context-status{font-size:.72rem;line-height:1.5;margin:8px 0}
.context-caution{color:#fbbf24}
.context-muted{color:var(--text-muted)}
.context-unknown{color:var(--text-secondary)}
.alternate-names,.context-warnings{font-size:.67rem;line-height:1.5;color:var(--text-muted);margin:6px 0}
.context-warnings{color:#fbbf24}
.evidence-details{margin-top:10px;padding-top:9px;border-top:1px solid var(--border-glass);font-size:.72rem;color:var(--text-secondary)}
.evidence-details summary{cursor:pointer;color:var(--teal-soft)}
.evidence-record{margin-top:10px;padding:9px;border-radius:8px;background:rgba(148,163,184,.045)}
.evidence-meta{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:.66rem}
.evidence-meta span{color:var(--text-muted)}
.evidence-record blockquote{margin:8px 0;padding-left:9px;border-left:2px solid var(--border-glass);font-size:.72rem;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere}
.evidence-terms{font-size:.65rem;color:var(--text-muted);line-height:1.5}
.source-status{display:flex;flex-direction:column;gap:3px;margin-top:8px;padding-top:7px;border-top:1px dashed var(--border-glass);font-size:.63rem;color:var(--text-muted);overflow-wrap:anywhere}
.source-status strong{color:var(--text-secondary)}
.evidence-more,.source-summary{font-size:.65rem;line-height:1.5;color:var(--text-muted);margin-top:8px}
.catalogue-state{margin-top:15px;padding:14px;border:1px solid var(--border-glass);border-radius:10px;font-size:.82rem;line-height:1.5;color:var(--text-secondary)}
.catalogue-error{border-color:rgba(248,113,113,.45);color:#fca5a5}
.catalogue-retry{margin-top:8px;padding:7px 10px;border:1px solid var(--border-glass);border-radius:8px;background:transparent;color:var(--text-primary)}
.catalogue-footer{margin-top:16px;padding-top:12px;border-top:1px solid var(--border-glass);font-size:.68rem;line-height:1.5;color:var(--text-muted)}
@media(max-width:900px){.catalogue-list{grid-template-columns:1fr}}
@media(max-width:620px){.catalogue-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.post-prediction-catalogue{padding:16px}}
</style>
